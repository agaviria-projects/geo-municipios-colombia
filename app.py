from pathlib import Path
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from src.generar_informe import generar_informe


BASE_DIR = Path(__file__).resolve().parent
CARPETA_ENTRADA = BASE_DIR / "entrada"
CARPETA_SALIDA = BASE_DIR / "salida"
CARPETA_CARTOGRAFIA = BASE_DIR / "data" / "limites_municipales"


class AplicacionMunicipios:
    def __init__(self, ventana):
        self.ventana = ventana
        self.ruta_archivo = None
        self.ruta_resultado = None

        self._preparar_carpetas()
        self._configurar_ventana()
        self._crear_estilos()
        self._crear_interfaz()
        self._buscar_archivo_inicial()

    def _preparar_carpetas(self):
        for carpeta in (
            CARPETA_ENTRADA,
            CARPETA_SALIDA,
            CARPETA_CARTOGRAFIA,
        ):
            carpeta.mkdir(parents=True, exist_ok=True)

    def _configurar_ventana(self):
        self.ventana.title("Ubicación de Municipios por Coordenadas")
        self.ventana.geometry("820x650")
        self.ventana.minsize(760, 610)
        self.ventana.configure(bg="#F1F5F9")

    def _crear_estilos(self):
        estilo = ttk.Style()
        estilo.theme_use("clam")

        estilo.configure(
            "Principal.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=(18, 12),
            background="#15803D",
            foreground="white",
        )
        estilo.map(
            "Principal.TButton",
            background=[
                ("active", "#166534"),
                ("disabled", "#94A3B8"),
            ],
        )
        estilo.configure(
            "Secundario.TButton",
            font=("Segoe UI", 10),
            padding=(15, 9),
        )
        estilo.configure(
            "Horizontal.TProgressbar",
            background="#16A34A",
            troughcolor="#CBD5E1",
        )

    def _crear_interfaz(self):
        contenedor = tk.Frame(
            self.ventana,
            bg="#F1F5F9",
            padx=40,
            pady=28,
        )
        contenedor.pack(fill="both", expand=True)

        tk.Label(
            contenedor,
            text="Ubicación de municipios",
            font=("Segoe UI", 24, "bold"),
            fg="#14532D",
            bg="#F1F5F9",
        ).pack(pady=(0, 5))

        tk.Label(
            contenedor,
            text=(
                "Cruce local de coordenadas WGS84 con cartografía municipal"
            ),
            font=("Segoe UI", 10),
            fg="#475569",
            bg="#F1F5F9",
        ).pack(pady=(0, 22))

        tarjeta = tk.Frame(
            contenedor,
            bg="white",
            highlightbackground="#CBD5E1",
            highlightthickness=1,
            padx=25,
            pady=24,
        )
        tarjeta.pack(fill="both", expand=True)

        tk.Label(
            tarjeta,
            text="1. Cartografía municipal local",
            font=("Segoe UI", 11, "bold"),
            fg="#1E293B",
            bg="white",
        ).pack(anchor="w")

        tk.Label(
            tarjeta,
            text=(
                "Ubica el GeoJSON o Shapefile oficial dentro de "
                "data/limites_municipales. La aplicación no descarga datos."
            ),
            font=("Segoe UI", 9),
            fg="#64748B",
            bg="white",
            justify="left",
            wraplength=690,
        ).pack(anchor="w", pady=(4, 8))

        ttk.Button(
            tarjeta,
            text="Abrir carpeta de cartografía",
            style="Secundario.TButton",
            command=self._abrir_carpeta_cartografia,
        ).pack(fill="x", pady=(0, 18))

        tk.Label(
            tarjeta,
            text="2. Archivo Excel de coordenadas",
            font=("Segoe UI", 11, "bold"),
            fg="#1E293B",
            bg="white",
        ).pack(anchor="w")

        self.texto_archivo = tk.StringVar(
            value="No se ha seleccionado ningún archivo"
        )
        tk.Label(
            tarjeta,
            textvariable=self.texto_archivo,
            font=("Segoe UI", 9),
            fg="#64748B",
            bg="#F8FAFC",
            anchor="w",
            justify="left",
            padx=12,
            pady=10,
            relief="solid",
            borderwidth=1,
            wraplength=680,
        ).pack(fill="x", pady=(8, 10))

        self.boton_seleccionar = ttk.Button(
            tarjeta,
            text="Seleccionar archivo Excel",
            style="Secundario.TButton",
            command=self._seleccionar_archivo,
        )
        self.boton_seleccionar.pack(fill="x")

        self.boton_generar = ttk.Button(
            tarjeta,
            text="Generar informe de municipios",
            style="Principal.TButton",
            command=self._iniciar_proceso,
        )
        self.boton_generar.pack(fill="x", pady=(15, 10))

        self.barra_progreso = ttk.Progressbar(
            tarjeta,
            mode="indeterminate",
            style="Horizontal.TProgressbar",
        )
        self.barra_progreso.pack(fill="x", pady=(4, 8))

        self.texto_estado = tk.StringVar(
            value="Seleccione el archivo que desea procesar."
        )
        tk.Label(
            tarjeta,
            textvariable=self.texto_estado,
            font=("Segoe UI", 9),
            fg="#334155",
            bg="white",
            wraplength=680,
            justify="center",
        ).pack(pady=4)

        self.boton_abrir = ttk.Button(
            tarjeta,
            text="Abrir archivo generado",
            style="Secundario.TButton",
            command=self._abrir_resultado,
            state="disabled",
        )
        self.boton_abrir.pack(fill="x", pady=(8, 0))

    def _buscar_archivo_inicial(self):
        archivos = sorted(
            list(CARPETA_ENTRADA.glob("*.xlsx"))
            + list(CARPETA_ENTRADA.glob("*.xls"))
        )
        if archivos:
            self._establecer_archivo(archivos[0])

    def _seleccionar_archivo(self):
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo de coordenadas",
            initialdir=CARPETA_ENTRADA,
            filetypes=[
                ("Archivos de Excel", "*.xlsx *.xls"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if ruta:
            self._establecer_archivo(Path(ruta))

    def _establecer_archivo(self, ruta):
        self.ruta_archivo = Path(ruta)
        self.ruta_resultado = None
        self.texto_archivo.set(str(self.ruta_archivo))
        self.texto_estado.set("Archivo listo para procesar.")
        self.boton_abrir.configure(state="disabled")

    def _iniciar_proceso(self):
        if self.ruta_archivo is None:
            messagebox.showwarning(
                "Archivo requerido",
                "Primero debes seleccionar el archivo Excel.",
            )
            return

        self.boton_generar.configure(state="disabled")
        self.boton_seleccionar.configure(state="disabled")
        self.boton_abrir.configure(state="disabled")
        self.barra_progreso.start(10)
        self.texto_estado.set(
            "Validando cartografía local y procesando coordenadas..."
        )

        threading.Thread(
            target=self._ejecutar_proceso,
            daemon=True,
        ).start()

    def _ejecutar_proceso(self):
        try:
            ruta_salida, resumen = generar_informe(self.ruta_archivo)
            self.ruta_resultado = ruta_salida
            self.ventana.after(
                0,
                lambda: self._proceso_finalizado(resumen),
            )
        except Exception as error:
            mensaje = str(error) or type(error).__name__
            self.ventana.after(
                0,
                lambda texto=mensaje: self._mostrar_error(texto),
            )

    def _proceso_finalizado(self, resumen):
        self._restaurar_controles()
        self.boton_abrir.configure(state="normal")
        self.texto_estado.set(
            f"Informe generado: {self.ruta_resultado.name}"
        )

        messagebox.showinfo(
            "Proceso finalizado",
            (
                "Proceso terminado correctamente.\n\n"
                f"Registros procesados: {resumen['total']}\n"
                f"Municipios identificados: {resumen['identificados']}\n"
                f"Cerca del límite: {resumen['limites']}\n"
                f"Coordenadas inválidas: {resumen['invalidos']}\n"
                f"Sin identificar: {resumen['sin_identificar']}\n"
                f"Cartografía: {resumen['cartografia']}\n\n"
                f"Archivo generado:\n{self.ruta_resultado}"
            ),
        )

    def _mostrar_error(self, mensaje):
        self._restaurar_controles()
        self.texto_estado.set("El proceso no pudo finalizar.")
        messagebox.showerror("No fue posible generar el informe", mensaje)

    def _restaurar_controles(self):
        self.barra_progreso.stop()
        self.boton_generar.configure(state="normal")
        self.boton_seleccionar.configure(state="normal")

    def _abrir_resultado(self):
        if self.ruta_resultado is None or not self.ruta_resultado.exists():
            messagebox.showwarning(
                "Archivo no encontrado",
                "Todavía no existe un informe generado.",
            )
            return

        self._abrir_ruta(self.ruta_resultado)

    def _abrir_carpeta_cartografia(self):
        CARPETA_CARTOGRAFIA.mkdir(parents=True, exist_ok=True)
        self._abrir_ruta(CARPETA_CARTOGRAFIA)

    def _abrir_ruta(self, ruta):
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(ruta))
            elif sys.platform == "darwin":
                subprocess.run(["open", str(ruta)], check=False)
            else:
                subprocess.run(["xdg-open", str(ruta)], check=False)
        except Exception as error:
            messagebox.showerror(
                "No fue posible abrir la ruta",
                str(error),
            )


if __name__ == "__main__":
    ventana_principal = tk.Tk()
    AplicacionMunicipios(ventana_principal)
    ventana_principal.mainloop()

