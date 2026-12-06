"""
chao_silence: graba, recorta silencios y guarda en la carpeta del proyecto.

Instalación (una sola vez):
    pip install sounddevice soundfile numpy

Estructura que crea dentro de la carpeta del proyecto:
    <proyecto>/originales/toma_001.wav         (grabación sin tocar)
    <proyecto>/limpios/toma_001_limpio.wav     (con silencios recortados)
"""
import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
import sounddevice as sd
import soundfile as sf

CONFIG = Path.home() / ".chao_silence.json"
SUBTIPO = "PCM_24"  # profundidad de bits al guardar


# ---------------------------------------------------------------- recorte
def recortar(data, sr, umbral_db, silencio_min_ms, margen_ms):
    """Devuelve el audio sin los silencios largos. Funciona con mono o estéreo."""
    mono = data if data.ndim == 1 else data.mean(axis=1)
    frame = max(1, int(sr * 0.01))  # ventanas de 10 ms
    n = len(mono) // frame
    if n == 0:
        return data

    bloques = mono[: n * frame].reshape(n, frame)
    rms = np.sqrt((bloques ** 2).mean(axis=1))
    db = 20 * np.log10(rms + 1e-10)
    activo = db > umbral_db

    min_fr = max(1, int(silencio_min_ms / 10))
    margen_fr = int(margen_ms / 10)
    conservar = np.zeros(n, dtype=bool)

    i = 0
    while i < n:
        j = i
        while j < n and activo[j] == activo[i]:
            j += 1
        if activo[i] or (j - i) < min_fr:
            conservar[i:j] = True  # sonido, o pausa corta natural
        else:
            # silencio largo: se conserva solo un margen en los bordes
            if i > 0:
                conservar[i : i + margen_fr] = True
            if j < n:
                conservar[max(i, j - margen_fr) : j] = True
        i = j

    mascara = np.repeat(conservar, frame)
    resto = len(data) - len(mascara)
    if resto > 0:
        mascara = np.concatenate([mascara, np.full(resto, conservar[-1])])
    return data[mascara]


# ------------------------------------------------------------------- app
class App:
    def __init__(self, root):
        self.root = root
        root.title("chao_silence")
        root.geometry("560x470")

        self.stream = None
        self.frames = []
        self.peak = 0.0
        self.t_inicio = 0.0
        self.original = None
        self.recortado = None
        self.sr = 48000
        self.nombre = None

        cfg = self._leer_config()
        self.carpeta = Path(cfg["carpeta"]) if cfg.get("carpeta") else None

        self._construir_ui(cfg)
        root.bind("<F9>", lambda e: self.alternar_grabacion())
        root.protocol("WM_DELETE_WINDOW", self.cerrar)
        self._actualizar_ui()

    # -- configuración
    def _leer_config(self):
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _guardar_config(self):
        try:
            CONFIG.write_text(
                json.dumps(
                    {
                        "carpeta": str(self.carpeta) if self.carpeta else "",
                        "dispositivo": self.cb_mic.get(),
                    }
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    # -- interfaz
    def _construir_ui(self, cfg):
        p = {"padx": 12, "pady": 6}

        f1 = ttk.Frame(self.root)
        f1.pack(fill="x", **p)
        ttk.Label(f1, text="Proyecto:").pack(side="left")
        self.lbl_carpeta = ttk.Label(f1, text="(sin elegir)", foreground="#555")
        self.lbl_carpeta.pack(side="left", padx=8, fill="x", expand=True)
        ttk.Button(f1, text="Elegir carpeta", command=self.elegir_carpeta).pack(side="right")

        f2 = ttk.Frame(self.root)
        f2.pack(fill="x", **p)
        ttk.Label(f2, text="Micrófono:").pack(side="left")
        self.dispositivos = [
            f"{i}: {d['name']}"
            for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0
        ]
        self.cb_mic = ttk.Combobox(f2, values=self.dispositivos, state="readonly")
        self.cb_mic.pack(side="left", padx=8, fill="x", expand=True)
        if cfg.get("dispositivo") in self.dispositivos:
            self.cb_mic.set(cfg["dispositivo"])
        elif self.dispositivos:
            self.cb_mic.current(0)
        self.cb_mic.bind("<<ComboboxSelected>>", lambda e: self._guardar_config())

        f3 = ttk.Frame(self.root)
        f3.pack(fill="x", **p)
        self.btn_rec = ttk.Button(f3, text="● Grabar (F9)", command=self.alternar_grabacion)
        self.btn_rec.pack(side="left")
        self.lbl_tiempo = ttk.Label(f3, text="00:00", font=("Segoe UI", 14))
        self.lbl_tiempo.pack(side="left", padx=12)
        self.nivel = ttk.Progressbar(f3, maximum=100, length=200)
        self.nivel.pack(side="right")

        ajustes = ttk.LabelFrame(self.root, text="Ajustes de recorte")
        ajustes.pack(fill="x", **p)
        self.v_umbral = tk.DoubleVar(value=-40)
        self.v_silencio = tk.DoubleVar(value=400)
        self.v_margen = tk.DoubleVar(value=150)
        self._slider(ajustes, "Umbral (dB)", self.v_umbral, -70, -20, " dB")
        self._slider(ajustes, "Silencio mínimo", self.v_silencio, 100, 1500, " ms")
        self._slider(ajustes, "Margen", self.v_margen, 0, 400, " ms")

        f4 = ttk.Frame(self.root)
        f4.pack(fill="x", **p)
        ttk.Button(f4, text="▶ Original", command=lambda: self.reproducir(self.original)).pack(side="left")
        ttk.Button(f4, text="▶ Recortado", command=lambda: self.reproducir(self.recortado)).pack(side="left", padx=6)
        ttk.Button(f4, text="■ Parar", command=sd.stop).pack(side="left")
        ttk.Button(f4, text="Recortar de nuevo", command=self.recortar_y_guardar).pack(side="right")

        f5 = ttk.Frame(self.root)
        f5.pack(fill="x", **p)
        ttk.Button(f5, text="Importar un WAV existente...", command=self.importar).pack(side="left")

        self.lbl_info = ttk.Label(self.root, text="Elige una carpeta de proyecto y presiona Grabar.", wraplength=520)
        self.lbl_info.pack(fill="x", **p)

        if self.carpeta:
            self.lbl_carpeta.config(text=str(self.carpeta))

    def _slider(self, padre, texto, var, minimo, maximo, unidad):
        fila = ttk.Frame(padre)
        fila.pack(fill="x", padx=8, pady=2)
        ttk.Label(fila, text=texto, width=16).pack(side="left")
        valor = ttk.Label(fila, text=f"{int(var.get())}{unidad}", width=9)
        valor.pack(side="right")

        def al_mover(v):
            var.set(round(float(v)))
            valor.config(text=f"{int(var.get())}{unidad}")

        ttk.Scale(fila, from_=minimo, to=maximo, variable=var, command=al_mover).pack(
            side="left", fill="x", expand=True
        )

    # -- carpeta y nombres
    def elegir_carpeta(self):
        ruta = filedialog.askdirectory(title="Carpeta del proyecto de video")
        if ruta:
            self.carpeta = Path(ruta)
            self.lbl_carpeta.config(text=ruta)
            self._guardar_config()

    def _siguiente_nombre(self):
        originales = self.carpeta / "originales"
        n = 1
        while (originales / f"toma_{n:03d}.wav").exists():
            n += 1
        return f"toma_{n:03d}"

    # -- grabación
    def alternar_grabacion(self):
        if self.stream is None:
            self.iniciar()
        else:
            self.detener()

    def iniciar(self):
        if not self.carpeta:
            messagebox.showwarning("Falta la carpeta", "Primero elige la carpeta del proyecto.")
            return
        if not self.cb_mic.get():
            messagebox.showwarning("Sin micrófono", "No hay un micrófono seleccionado.")
            return
        idx = int(self.cb_mic.get().split(":")[0])
        self.sr = int(sd.query_devices(idx)["default_samplerate"])
        self.frames = []
        sd.stop()

        def callback(indata, n, t, status):
            self.frames.append(indata.copy())
            self.peak = float(np.abs(indata).max())

        try:
            self.stream = sd.InputStream(
                device=idx, channels=1, samplerate=self.sr, dtype="float32", callback=callback
            )
            self.stream.start()
        except Exception as e:
            self.stream = None
            messagebox.showerror("No se pudo grabar", str(e))
            return
        self.t_inicio = time.time()
        self.btn_rec.config(text="■ Detener (F9)")
        self.lbl_info.config(text="Grabando...")

    def detener(self):
        self.stream.stop()
        self.stream.close()
        self.stream = None
        self.btn_rec.config(text="● Grabar (F9)")
        self.nivel["value"] = 0
        if not self.frames:
            return
        data = np.concatenate(self.frames)[:, 0]
        self.nombre = self._siguiente_nombre()
        (self.carpeta / "originales").mkdir(parents=True, exist_ok=True)
        sf.write(self.carpeta / "originales" / f"{self.nombre}.wav", data, self.sr, subtype=SUBTIPO)
        self.original = data
        self.recortar_y_guardar()

    # -- recorte
    def recortar_y_guardar(self):
        if self.original is None:
            messagebox.showinfo("Sin audio", "Graba o importa un audio primero.")
            return
        self.recortado = recortar(
            self.original, self.sr, self.v_umbral.get(), self.v_silencio.get(), self.v_margen.get()
        )
        if len(self.recortado) == 0:
            self.lbl_info.config(text="No se detectó sonido con ese umbral. Súbelo (más cerca de -20).")
            return
        (self.carpeta / "limpios").mkdir(parents=True, exist_ok=True)
        destino = self.carpeta / "limpios" / f"{self.nombre}_limpio.wav"
        sf.write(destino, self.recortado, self.sr, subtype=SUBTIPO)
        dur_o = len(self.original) / self.sr
        dur_r = len(self.recortado) / self.sr
        self.lbl_info.config(text=f"{self.nombre}: {dur_o:.1f}s -> {dur_r:.1f}s\nGuardado en: {destino}")

    def importar(self):
        if not self.carpeta:
            messagebox.showwarning("Falta la carpeta", "Primero elige la carpeta del proyecto.")
            return
        ruta = filedialog.askopenfilename(filetypes=[("WAV", "*.wav")])
        if not ruta:
            return
        data, self.sr = sf.read(ruta, dtype="float32")
        self.original = data
        self.nombre = Path(ruta).stem
        self.recortar_y_guardar()

    # -- reproducción
    def reproducir(self, data):
        if data is None or len(data) == 0:
            return
        sd.stop()
        sd.play(data, self.sr)

    # -- bucle de interfaz
    def _actualizar_ui(self):
        if self.stream is not None:
            seg = int(time.time() - self.t_inicio)
            self.lbl_tiempo.config(text=f"{seg // 60:02d}:{seg % 60:02d}")
            self.nivel["value"] = min(100, self.peak * 100)
        self.root.after(50, self._actualizar_ui)

    def cerrar(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
        sd.stop()
        self._guardar_config()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
