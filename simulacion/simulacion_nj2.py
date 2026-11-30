#!/usr/bin/env python3
"""Simulacion del lazo de temperatura de un chiller Trane RTAA-300 (datacenter NJ2).

TFI Teoria de Control. Modela el lazo cerrado del trabajo:

    referencia (V) -> comparador -> PID -> actuador -> sumas A y B -> proceso -> salida
                          ^------------------ transductor NTC <-----------------|

Parametros tomados de las fuentes: capacidad 1055 kW, 511 L en el evaporador y
tabla tension-temperatura del NTC de Trane.
Parametros supuestos (no publicados): carga base, salto termico de fabrica en NJ2,
constantes de tiempo del actuador y del sensor, y ganancias del PID.

Uso:
    python3 simulacion_nj2.py
    python3 simulacion_nj2.py --kp 3000 --ki 40 --kd 15000
    python3 simulacion_nj2.py --pico 300,240,150 --compresor 1500,300,1
    python3 simulacion_nj2.py --sin-calor --sin-tension --salida resultados

Formato de cada perturbacion: inicio_s,duracion_s,magnitud
    --pico       magnitud en kW de calor adicional
    --calor      magnitud en % de la capacidad nominal que se pierde
    --compresor  magnitud en cantidad de compresores detenidos (1 o 2)
    --tension    magnitud en % de variacion de la tension (por ejemplo -10)
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# --- Datos del equipo ----------------------------------------------------------
TON_KW = 3.51685
Q_NOM_KW = 300 * TON_KW            # capacidad nominal del RTAA-300
Q_COMPRESOR_KW = 100 * TON_KW      # cada uno de los 3 compresores
MASA_KG = 135 * 3.78541            # 135 galones de agua en el evaporador
CP_KJ = 4.186                      # kJ/(kg.C)
SALTO_C = 10 / 1.8                 # salto termico de diseno: 10 F (valor de fabrica)
CAUDAL_KG_S = Q_NOM_KW / (CP_KJ * SALTO_C)
TAU_P_S = MASA_KG / CAUDAL_KG_S    # constante de tiempo del proceso
K_C_KW = 1 / (CAUDAL_KG_S * CP_KJ)  # ganancia del proceso
U_MIN, U_MAX = 10.0, 100.0         # carga minima y maxima (%)

# Tabla de Trane: tension del NTC cada 1 F, de 30 F a 79 F
TABLA_V = np.array([
    3.120, 3.086, 3.047, 3.018, 2.983, 2.949, 2.910, 2.876, 2.842, 2.808,
    2.773, 2.739, 2.705, 2.671, 2.637, 2.603, 2.568, 2.534, 2.505, 2.471,
    2.437, 2.402, 2.368, 2.334, 2.305, 2.271, 2.236, 2.207, 2.173, 2.144,
    2.109, 2.080, 2.046, 2.017, 1.987, 1.958, 1.924, 1.895, 1.865, 1.836,
    1.807, 1.777, 1.753, 1.724, 1.694, 1.670, 1.641, 1.616, 1.587, 1.563,
])
TABLA_C = (np.arange(30.0, 80.0) - 32) / 1.8

THETA_R_C = (45 - 32) / 1.8        # referencia: 45 F
BANDA_C = 1 / 1.8                  # banda de error: +-1 F


def ntc_v(theta_c: float) -> float:
    """Tension del transductor para una temperatura en grados C."""
    return float(np.interp(theta_c, TABLA_C, TABLA_V))


REF_V = ntc_v(THETA_R_C)
BANDA_V = (ntc_v(THETA_R_C - BANDA_C) - ntc_v(THETA_R_C + BANDA_C)) / 2


# --- Configuracion -------------------------------------------------------------
@dataclass
class Evento:
    tipo: str           # pico | calor | compresor | tension
    inicio: float       # s
    duracion: float     # s
    magnitud: float

    def activo(self, t: float) -> bool:
        return self.inicio <= t < self.inicio + self.duracion


@dataclass
class Config:
    kp: float = 1500.0      # %/V
    ki: float = 40.0        # %/(V.s)
    kd: float = 15000.0     # %.s/V
    carga_base: float = 60.0  # % de capacidad (supuesto)
    tau_a: float = 30.0     # s (supuesto)
    tau_s: float = 10.0     # s (supuesto)
    t_fin: float = 2700.0   # s
    dt: float = 0.2         # paso de integracion, s
    ts: float = 1.0         # periodo de muestreo del controlador, s
    eventos: list[Evento] = field(default_factory=list)


ESCENARIO = [
    Evento("pico", 300, 240, 150),
    Evento("calor", 900, 300, 15),
    Evento("compresor", 1500, 300, 1),
    Evento("tension", 2100, 120, -10),
]


# --- Simulacion ----------------------------------------------------------------
def simular(c: Config) -> dict[str, np.ndarray]:
    n = int(round(c.t_fin / c.dt)) + 1
    pasos_ts = int(round(c.ts / c.dt))
    q0 = c.carga_base / 100 * Q_NOM_KW
    theta_e = THETA_R_C + K_C_KW * q0     # agua de retorno en equilibrio

    theta = theta_s = THETA_R_C
    q = q0
    integ = c.carga_base
    e_prev = 0.0
    u = c.carga_base
    p = d = e = 0.0
    f = REF_V

    salida = {k: np.zeros(n) for k in
              ("t", "theta", "e", "f", "u", "p", "i", "d", "q", "q_neta", "d_a", "d_b")}

    for k in range(n):
        t = k * c.dt

        if k % pasos_ts == 0:                         # controlador digital
            f = ntc_v(theta_s)
            e = REF_V - f
            p = c.kp * e
            d = c.kd * (e - e_prev) / c.ts if k > 0 else 0.0
            e_prev = e
            nuevo_i = integ + c.ki * e * c.ts
            u_sin_lim = p + nuevo_i + d
            u = min(U_MAX, max(U_MIN, u_sin_lim))
            satura_arriba = u_sin_lim > U_MAX and e > 0
            satura_abajo = u_sin_lim < U_MIN and e < 0
            if not (satura_arriba or satura_abajo):   # antiwindup
                integ = nuevo_i

        d_a = 0.0
        d_b = 0.0
        for ev in c.eventos:
            if not ev.activo(t):
                continue
            if ev.tipo == "pico":
                d_b += ev.magnitud
            elif ev.tipo == "calor":
                d_a -= ev.magnitud / 100 * Q_NOM_KW
            elif ev.tipo == "compresor":
                d_a -= ev.magnitud * Q_COMPRESOR_KW
            elif ev.tipo == "tension":
                d_a += q * ev.magnitud / 100

        q_ef = max(0.0, q + d_a)
        q_neta = q_ef - d_b

        salida["t"][k] = t
        salida["theta"][k] = theta
        salida["e"][k] = e
        salida["f"][k] = f
        salida["u"][k] = u
        salida["p"][k] = p
        salida["i"][k] = integ
        salida["d"][k] = d
        salida["q"][k] = q
        salida["q_neta"][k] = q_neta
        salida["d_a"][k] = d_a
        salida["d_b"][k] = d_b

        q_cmd = u / 100 * Q_NOM_KW
        q += c.dt * (q_cmd - q) / c.tau_a
        theta += c.dt * (theta_e - K_C_KW * q_neta - theta) / TAU_P_S
        theta_s += c.dt * (theta - theta_s) / c.tau_s

    return salida


def metricas(r: dict[str, np.ndarray], c: Config) -> list[dict]:
    """Desvio maximo y tiempo fuera de la banda de +-1 F para cada perturbacion."""
    filas = []
    for i, ev in enumerate(sorted(c.eventos, key=lambda e: e.inicio)):
        fin = ev.inicio + ev.duracion
        siguientes = [e.inicio for e in c.eventos if e.inicio > ev.inicio]
        limite = min(siguientes + [c.t_fin])
        ventana = (r["t"] >= ev.inicio) & (r["t"] <= limite)
        desvio = r["theta"][ventana] - THETA_R_C
        pico = float(desvio[np.argmax(np.abs(desvio))])
        filas.append({
            "tipo": ev.tipo, "inicio_s": ev.inicio, "fin_s": fin,
            "desvio_max_C": pico,
            "tiempo_fuera_de_banda_s": float(np.count_nonzero(np.abs(desvio) > BANDA_C) * c.dt),
            "error_al_finalizar_V": float(np.interp(min(fin - c.ts, c.t_fin), r["t"], r["e"])),
        })
    return filas


# --- Graficos ------------------------------------------------------------------
NOMBRES = {
    "pico": "Pico de carga",
    "calor": "Calor exterior",
    "compresor": "Detención de compresor",
    "tension": "Variación de tensión",
}


def _sombrear(ax, eventos):
    for ev in eventos:
        ax.axvspan(ev.inicio / 60, (ev.inicio + ev.duracion) / 60, color="#8a93a0", alpha=0.14, lw=0)


def _rotular(ax, eventos):
    arriba = ax.get_ylim()[1]
    for ev in eventos:
        ax.text((ev.inicio + ev.duracion / 2) / 60, arriba, NOMBRES[ev.tipo], ha="center",
                va="bottom", fontsize=8.5, color="#3f4752")


def graficar(r, c, carpeta: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.color": "#e4e7eb", "grid.linewidth": 0.8,
                         "figure.dpi": 150})
    t = r["t"] / 60
    azul = "#2a78d6"
    naranja = "#c8691e"
    verde = "#1f9d7a"

    # 1) Error
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.axhspan(-BANDA_V, BANDA_V, color=verde, alpha=0.13, lw=0, label=f"Banda de ±1 °F (±{BANDA_V:.3f} V)".replace(".", ","))
    ax.axhline(0, color="#3f4752", lw=0.9)
    ax.plot(t, r["e"], color=azul, lw=1.8, label="Error e(t)")
    ax.set_xlim(0, c.t_fin / 60)
    ax.set_xlabel("Tiempo (min)")
    ax.set_ylabel("Error e(t) (V)")
    margen = max(abs(r["e"]).max() * 1.2, BANDA_V * 1.8)
    ax.set_ylim(-margen, margen)
    _sombrear(ax, c.eventos)
    _rotular(ax, c.eventos)
    ax.legend(loc="lower right", frameon=False)
    ax.set_title(f"Señal de error  |  Kp={c.kp:g}  Ki={c.ki:g}  Kd={c.kd:g}", loc="left", pad=20, fontsize=11)
    fig.tight_layout()
    fig.savefig(carpeta / "error.png")
    plt.close(fig)

    # 2) Estado del sistema
    fig, axs = plt.subplots(3, 1, figsize=(10, 8.2), sharex=True, height_ratios=[1.3, 1, 1])
    ax = axs[0]
    ax.axhspan(THETA_R_C - BANDA_C, THETA_R_C + BANDA_C, color=verde, alpha=0.13, lw=0, label="Banda de ±1 °F")
    ax.axhline(THETA_R_C, color="#3f4752", lw=0.9, ls="--", label="Referencia 7,2 °C (45 °F)")
    ax.plot(t, r["theta"], color=azul, lw=1.8, label="Temperatura de salida θ(t)")
    ax.set_ylabel("Temperatura (°C)")
    ax.margins(y=0.42)
    _sombrear(ax, c.eventos)
    _rotular(ax, c.eventos)
    ax.legend(loc="lower right", frameon=False, ncol=3)

    ax = axs[1]
    ax.plot(t, r["u"], color=azul, lw=1.8, label="Salida u(t)")
    ax.plot(t, r["p"], color=naranja, lw=1.1, label="Proporcional")
    ax.plot(t, r["i"], color=verde, lw=1.1, label="Integral")
    ax.plot(t, r["d"], color="#7a5bc4", lw=1.1, label="Derivativa")
    ax.axhline(U_MAX, color="#8a93a0", lw=0.9, ls=":")
    ax.axhline(U_MIN, color="#8a93a0", lw=0.9, ls=":")
    ax.set_ylabel("Controlador (%)")
    _sombrear(ax, c.eventos)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1), frameon=False, ncol=4)

    ax = axs[2]
    ax.plot(t, r["q"], color=azul, lw=1.8, label="Potencia del actuador Q(t)")
    ax.plot(t, r["q_neta"], color=naranja, lw=1.3, label="Enfriamiento neto al proceso")
    ax.set_ylabel("Potencia (kW)")
    ax.set_xlabel("Tiempo (min)")
    ax.set_xlim(0, c.t_fin / 60)
    _sombrear(ax, c.eventos)
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1), frameon=False, ncol=2)

    fig.suptitle(f"Estado del sistema  |  Kp={c.kp:g}  Ki={c.ki:g}  Kd={c.kd:g}  |  carga base {c.carga_base:g} %",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(carpeta / "estado_sistema.png")
    plt.close(fig)


def guardar_csv(r, carpeta: Path):
    claves = list(r)
    with open(carpeta / "resultados.csv", "w", newline="") as a:
        w = csv.writer(a)
        w.writerow(claves)
        for fila in zip(*(r[k][::5] for k in claves)):
            w.writerow([f"{v:.5f}" for v in fila])


# --- Linea de comandos ---------------------------------------------------------
def _evento(tipo, texto):
    inicio, duracion, magnitud = (float(x) for x in texto.split(","))
    return Evento(tipo, inicio, duracion, magnitud)


def main():
    a = argparse.ArgumentParser(description="Simulación del lazo del chiller RTAA-300")
    d = Config()
    a.add_argument("--kp", type=float, default=d.kp, help="ganancia proporcional (%%/V)")
    a.add_argument("--ki", type=float, default=d.ki, help="ganancia integral (%%/(V.s))")
    a.add_argument("--kd", type=float, default=d.kd, help="ganancia derivativa (%%.s/V)")
    a.add_argument("--carga-base", type=float, default=d.carga_base, help="carga base (%%)")
    a.add_argument("--tau-a", type=float, default=d.tau_a, help="constante del actuador (s)")
    a.add_argument("--tau-s", type=float, default=d.tau_s, help="constante del sensor (s)")
    a.add_argument("--t-fin", type=float, default=d.t_fin, help="duración (s)")
    for tipo in NOMBRES:
        a.add_argument(f"--{tipo}", metavar="INICIO,DURACION,MAGNITUD")
        a.add_argument(f"--sin-{tipo}", action="store_true")
    a.add_argument("--salida", default=".", help="carpeta de resultados")
    args = a.parse_args()

    eventos = []
    for base in ESCENARIO:
        texto = getattr(args, base.tipo)
        if getattr(args, f"sin_{base.tipo}"):
            continue
        eventos.append(_evento(base.tipo, texto) if texto else base)

    c = Config(kp=args.kp, ki=args.ki, kd=args.kd, carga_base=args.carga_base,
               tau_a=args.tau_a, tau_s=args.tau_s, t_fin=args.t_fin, eventos=eventos)
    carpeta = Path(args.salida)
    carpeta.mkdir(parents=True, exist_ok=True)

    r = simular(c)
    guardar_csv(r, carpeta)
    graficar(r, c, carpeta)

    print(f"Proceso: tau = {TAU_P_S:.1f} s, K = {K_C_KW:.4f} C/kW; referencia = {REF_V:.3f} V")
    print(f"Error final: {r['e'][-1]:+.5f} V ({r['theta'][-1] - THETA_R_C:+.3f} C)")
    print(f"{'Perturbacion':<24}{'Desvio max (C)':>16}{'Tiempo fuera de banda (s)':>28}{'Error al finalizar (V)':>26}")
    for m in metricas(r, c):
        print(f"{NOMBRES[m['tipo']]:<24}{m['desvio_max_C']:>+16.3f}{m['tiempo_fuera_de_banda_s']:>28.0f}{m['error_al_finalizar_V']:>+26.5f}")


if __name__ == "__main__":
    main()
