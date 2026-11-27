# alarmas.py - Máquina de estados de la gestión de alarmas.
# Es lógica pura (no toca pines): recibe el tiempo en ms y el pico y RMS
# de cada ventana, y devuelve los eventos que se deben registrar o
# publicar. Así se puede probar igual en la PC y en el ESP32.
#
# ALARMA ENCLAVADA: una alarma sonora NO se apaga sola. Si el temblor termina
# sin que nadie la confirme, el evento se cierra pero la alarma sigue activa
# (LEDs y buzzer) hasta que se confirme con el botón físico o desde el dashboard.

REPOSO = "REPOSO"
VERIFICANDO = "VERIFICANDO"
LEVE = "LEVE"
MODERADO = "MODERADO"
FUERTE = "FUERTE"
CONFIRMADA = "CONFIRMADA"
ENFRIAMIENTO = "ENFRIAMIENTO"

NOMBRE_NIVEL = {0: "ninguno", 1: LEVE, 2: MODERADO, 3: FUERTE}
ESTADOS_ALARMA = (LEVE, MODERADO, FUERTE)


class GestorAlarmas:
    def __init__(self, cfg):
        self.umbral = {1: cfg.UMBRAL_LEVE, 2: cfg.UMBRAL_MODERADO, 3: cfg.UMBRAL_FUERTE}
        self.histeresis = cfg.HISTERESIS
        self.dur_min = int(cfg.DURACION_MIN_S * 1000)
        self.fin_evento = int(cfg.FIN_EVENTO_S * 1000)
        self.enfriamiento = int(cfg.ENFRIAMIENTO_S * 1000)
        self.escalamiento = int(cfg.ESCALAMIENTO_S * 1000)
        self.modo = cfg.MODO_INICIAL
        self.armado = cfg.ARMADO_INICIAL
        self.estado = REPOSO
        self.contador = 0
        self.t_fin_enfriamiento = 0
        self.snap = None            # evento ya terminado cuya alarma sigue sin confirmar
        self._limpiar_evento()

    # ------------------------------------------------------------------
    def _limpiar_evento(self):
        self.t_inicio = 0
        self.t_ultimo = 0
        self.t_alarma = 0
        self.nivel_max = 0
        self.pico_max = 0.0
        self.rms_max = 0.0
        self.escalada = False
        self.en_enfriamiento = False
        self.confirmado_por = None

    def nivel_de(self, pico):
        if pico >= self.umbral[3]:
            return 3
        if pico >= self.umbral[2]:
            return 2
        if pico >= self.umbral[1]:
            return 1
        return 0

    def _activo(self, pico):
        # Histéresis: entrar exige el umbral completo; seguir activo, solo el 80 %.
        if self.estado in (REPOSO, ENFRIAMIENTO):
            return pico >= self.umbral[1]
        return pico >= self.umbral[1] * self.histeresis

    def alarma_sonora(self):
        """True si el evento actual debe sonar según modo, armado y enfriamiento."""
        if not self.armado or self.nivel_max == 0:
            return False
        if self.nivel_max == 3:
            return True                      # fuerte suena siempre
        if self.modo == "noche" or self.en_enfriamiento:
            return False                     # leve/moderado: registro en silencio
        return True

    def _evento(self, tipo, t, **extra):
        d = {
            "tipo": tipo,
            "evento_id": self.contador,
            "t_ms": t,
            "nivel": NOMBRE_NIVEL[self.nivel_max],
            "pico_max_g": round(self.pico_max, 3),
            "rms_max_g": round(self.rms_max, 3),
            "duracion_s": round((self.t_ultimo - self.t_inicio) / 1000, 1),
            "modo": self.modo,
            "sonora": self.alarma_sonora(),
        }
        d.update(extra)
        return d

    def _instantanea(self):
        return {"evento_id": self.contador, "nivel": self.nivel_max, "pico": self.pico_max,
                "rms": self.rms_max, "duracion": (self.t_ultimo - self.t_inicio) / 1000,
                "t_alarma": self.t_alarma, "escalada": self.escalada, "modo": self.modo}

    def _evento_snap(self, tipo, t, **extra):
        v = self.snap
        d = {"tipo": tipo, "evento_id": v["evento_id"], "t_ms": t, "nivel": NOMBRE_NIVEL[v["nivel"]],
             "pico_max_g": round(v["pico"], 3), "rms_max_g": round(v["rms"], 3),
             "duracion_s": round(v["duracion"], 1), "modo": v["modo"], "sonora": True}
        d.update(extra)
        return d

    def alarma_pendiente(self):
        """True mientras haya una alarma sonora sin confirmar (en curso o de un evento ya terminado)."""
        return self.snap is not None or (self.estado in ESTADOS_ALARMA and self.alarma_sonora())

    # ------------------------------------------------------------------
    def actualizar(self, t, pico, rms):
        """Se llama en cada paso de ventana (cada 0,5 s). Devuelve eventos."""
        ev = []
        if self.snap is not None and not self.snap["escalada"] and t - self.snap["t_alarma"] >= self.escalamiento:
            self.snap["escalada"] = True        # la alarma enclavada también escala si nadie la atiende
            ev.append(self._evento_snap("escalamiento", t))
        activo = self._activo(pico)
        nivel = self.nivel_de(pico)

        if self.estado == ENFRIAMIENTO and t >= self.t_fin_enfriamiento:
            self.estado = REPOSO

        if self.estado in (REPOSO, ENFRIAMIENTO):
            if activo:
                venia_de_enfriamiento = self.estado == ENFRIAMIENTO
                self._limpiar_evento()
                self.en_enfriamiento = venia_de_enfriamiento
                self.t_inicio = self.t_ultimo = t
                self.nivel_max, self.pico_max, self.rms_max = nivel, pico, rms
                self.estado = VERIFICANDO
            return ev

        if self.estado == VERIFICANDO:
            if activo:
                self._acumular(t, pico, rms, nivel)
                if t - self.t_inicio >= self.dur_min:
                    self.contador += 1
                    self.estado = NOMBRE_NIVEL[self.nivel_max]
                    self.t_alarma = t
                    if self.alarma_sonora():
                        self.snap = None          # la alarma nueva toma el relevo de la anterior
                    ev.append(self._evento("inicio", t))
            else:
                ev.append(self._evento("descartado", t, motivo="duracion menor al minimo"))
                self.estado = ENFRIAMIENTO if self.en_enfriamiento else REPOSO
                self._limpiar_evento()
            return ev

        # Evento en curso: LEVE, MODERADO, FUERTE o CONFIRMADA
        if activo:
            nivel_previo = self.nivel_max
            self._acumular(t, pico, rms, nivel)
            if self.nivel_max > nivel_previo:
                # Sube de nivel. Si ya estaba confirmada, vuelve a alarmar.
                self.estado = NOMBRE_NIVEL[self.nivel_max]
                self.t_alarma = t
                self.escalada = False
                self.confirmado_por = None
                if self.alarma_sonora():
                    self.snap = None
                ev.append(self._evento("cambio_nivel", t))
        elif t - self.t_ultimo >= self.fin_evento:
            ev.append(self._evento("fin", t, confirmado_por=self.confirmado_por))
            if self.estado in ESTADOS_ALARMA and self.alarma_sonora():
                self.snap = self._instantanea()   # termina el temblor, pero la alarma sigue hasta confirmarla
            self.estado = ENFRIAMIENTO
            self.t_fin_enfriamiento = t + self.enfriamiento
            self._limpiar_evento()
            return ev

        if (self.estado in ESTADOS_ALARMA and self.alarma_sonora()
                and not self.escalada and t - self.t_alarma >= self.escalamiento):
            self.escalada = True
            ev.append(self._evento("escalamiento", t))
        return ev

    def _acumular(self, t, pico, rms, nivel):
        self.t_ultimo = t
        if nivel > self.nivel_max:
            self.nivel_max = nivel
        if pico > self.pico_max:
            self.pico_max = pico
        if rms > self.rms_max:
            self.rms_max = rms

    # ------------------------------------------------------------------
    def confirmar(self, t, origen):
        """Único modo de apagar una alarma: botón físico (origen 'boton') o dashboard ('dashboard')."""
        if self.estado in ESTADOS_ALARMA:
            self.snap = None
            self.estado = CONFIRMADA
            self.escalada = False
            self.confirmado_por = origen
            return [self._evento("confirmacion", t, origen=origen,
                                 respuesta_s=round((t - self.t_alarma) / 1000, 1))]
        if self.snap is not None:
            ev = self._evento_snap("confirmacion", t, origen=origen,
                                   respuesta_s=round((t - self.snap["t_alarma"]) / 1000, 1))
            self.snap = None
            return [ev]
        return []

    def configurar(self, datos):
        """Aplica un comando remoto de configuración (diccionario)."""
        for clave, nivel in (("leve", 1), ("moderado", 2), ("fuerte", 3)):
            if clave in datos:
                self.umbral[nivel] = float(datos[clave])
        if "duracion_min_s" in datos:
            self.dur_min = int(float(datos["duracion_min_s"]) * 1000)
        if "enfriamiento_s" in datos:
            self.enfriamiento = int(float(datos["enfriamiento_s"]) * 1000)
        if "escalamiento_s" in datos:
            self.escalamiento = int(float(datos["escalamiento_s"]) * 1000)
        if datos.get("modo") in ("normal", "noche"):
            self.modo = datos["modo"]
        if "armado" in datos:
            self.armado = bool(datos["armado"])

    def parametros(self):
        return {
            "leve": self.umbral[1], "moderado": self.umbral[2], "fuerte": self.umbral[3],
            "duracion_min_s": self.dur_min / 1000, "enfriamiento_s": self.enfriamiento / 1000,
            "escalamiento_s": self.escalamiento / 1000, "modo": self.modo, "armado": self.armado,
        }

    # ------------------------------------------------------------------
    def salidas(self, t):
        """Patrón de indicadores: (verde, amarillo, rojo, buzzer) como 0/1."""
        rapido = (t // 250) % 2          # 2 Hz
        lento = (t // 1000) % 2          # 0,5 Hz
        e = self.estado
        if not self.armado:
            return (lento, 0, 0, 0)
        if self.snap is not None and e not in ESTADOS_ALARMA:
            return self._patron(self.snap["nivel"], self.snap["escalada"], self.snap["t_alarma"], True, t)
        if e in (REPOSO, VERIFICANDO, ENFRIAMIENTO):
            return (1, 0, 0, 0)
        if e == CONFIRMADA:
            return (0, 1 if self.nivel_max < 3 else 0, 1 if self.nivel_max == 3 else 0, 0)
        return self._patron(self.nivel_max, self.escalada, self.t_alarma, self.alarma_sonora(), t)

    def _patron(self, nivel, escalada, t_alarma, suena, t):
        rapido = (t // 250) % 2
        if escalada:
            return (0, 1 - rapido, rapido, 1 if suena else 0)
        if nivel == 1:
            return (0, 1, 0, 1 if suena and (t - t_alarma) % 3000 < 150 else 0)
        if nivel == 2:
            return (0, rapido, 0, 1 if suena and (t - t_alarma) % 1000 < 200 else 0)
        return (0, 0, rapido, 1 if suena else 0)   # FUERTE
