# Control de Temperatura del Agua Helada en un Centro de Datos

Trabajo Final Integrador · Tecnologías de Automatización (Teoría de Control) · UTN-FRBA · K4521 · 2026-II

**Docente:** Prof. Drando. Omar Oscar Civale

**Alumno:** Andreacchio, Juan Cruz (209.709-6)

Simulación del lazo cerrado de temperatura del agua helada de un chiller Trane RTAA-300 del datacenter NJ2 (Weehawken, Nueva Jersey). Permite observar cómo actúa un controlador PID ante perturbaciones transitorias y cómo cambia la respuesta al modificar Kp, Ki y Kd.

## Link al código

- **Simulador online (sin instalar nada):** https://juanandreacchio.github.io/tfi-chiller-nj2/
- **Repositorio:** https://github.com/juanandreacchio/tfi-chiller-nj2
- **Simulación en Python:** [`simulacion/simulacion_nj2.py`](simulacion/simulacion_nj2.py)
- **Simulador interactivo:** [`simulador/index.html`](simulador/index.html)

## Entregables

Los documentos de la entrega están en la carpeta [`entregables/`](entregables/):

| Documento | Archivo |
| --- | --- |
| Trabajo Final Integrador | [`entregables/TFI - Control de Temperatura del Agua Helada - Andreacchio J.pdf`](<entregables/TFI - Control de Temperatura del Agua Helada - Andreacchio J.pdf>) |
| Informe de factibilidad de Machine Learning | [`entregables/Informe ML - Factibilidad de Machine Learning - Andreacchio J.pdf`](<entregables/Informe ML - Factibilidad de Machine Learning - Andreacchio J.pdf>) |
| Link TFI + ReadMe | [`entregables/K4521 - Link TFI + ReadMe - Andreacchio J - 2026-II.pdf`](<entregables/K4521 - Link TFI + ReadMe - Andreacchio J - 2026-II.pdf>) |

## Contenido del repositorio

```
tfi-chiller-nj2/
├── entregables/              Documentos de la entrega en PDF
│   ├── TFI - Control de Temperatura del Agua Helada - Andreacchio J.pdf
│   ├── Informe ML - Factibilidad de Machine Learning - Andreacchio J.pdf
│   └── K4521 - Link TFI + ReadMe - Andreacchio J - 2026-II.pdf
├── simulacion/
│   └── simulacion_nj2.py     Simulación del lazo (línea de comandos)
├── simulador/
│   └── index.html            Simulador interactivo en tiempo real (navegador)
├── resultados/
│   ├── estado_sistema.png    Temperatura del agua en el tiempo
│   ├── error.png             Señal de error en el tiempo
│   └── resultados.csv        Señales de la simulación
├── .github/workflows/
│   └── pages.yml             Publica el simulador en GitHub Pages
├── requirements.txt          Dependencias de Python
└── README.md
```

## Recursos necesarios

| Recurso | Para qué | Versión |
| --- | --- | --- |
| Python | Ejecutar la simulación | 3.10 o superior |
| NumPy | Cálculo numérico | 1.24 o superior |
| Matplotlib | Generar los gráficos | 3.7 o superior |
| Navegador web (Chrome, Firefox, Edge o Safari) | Abrir el simulador interactivo | Versión actual |
| Git (opcional) | Clonar el repositorio | Cualquiera |

No se necesita ningún otro programa ni conexión a internet. El simulador interactivo solo usa internet para descargar la tipografía; sin conexión funciona igual, con la fuente del sistema.

## Instrucciones de acceso

### 1. Descargar el repositorio

Con Git:

```bash
git clone https://github.com/juanandreacchio/tfi-chiller-nj2.git
cd tfi-chiller-nj2
```

Sin Git: en la página del repositorio, **Code → Download ZIP**, y descomprimir el archivo.

### 2. Simulador interactivo

Entrar a https://juanandreacchio.github.io/tfi-chiller-nj2/ desde cualquier navegador. También se puede abrir el archivo `simulador/index.html` con doble clic. En ambos casos no requiere instalación.

- **Reproducir:** la simulación corre sin límite de tiempo, a velocidad real o acelerada (×10, ×60). **Cortar acá** la detiene y evalúa los resultados hasta ese instante.
- **Ganancias del PID:** Kp, Ki y Kd se ajustan con los controles deslizantes. Los botones precargan sintonías de ejemplo (inicial, Kp excesivo, Ki excesivo, sin derivativa, solo P).
- **Perturbaciones:** cada una se invoca con su inicio, duración y magnitud. Durante la reproducción, se aplica en el instante actual.
- **Gráficos:** temperatura θ(t) en °C, error e(t) en V, acción del controlador en % y potencia de enfriamiento en kW, todos en función del tiempo en minutos.

### 3. Simulación en Python

Instalar las dependencias:

```bash
pip install -r requirements.txt
```

Ejecutar el escenario completo (las cuatro perturbaciones, sintonía inicial):

```bash
python simulacion/simulacion_nj2.py --salida resultados
```

Genera en la carpeta `resultados` los gráficos `estado_sistema.png` y `error.png`, el archivo `resultados.csv` y, en la consola, el desvío máximo y el tiempo fuera de banda de cada perturbación.

Otros ejemplos:

```bash
# Cambiar las ganancias del PID
python simulacion/simulacion_nj2.py --kp 8000 --ki 40 --kd 15000

# Definir una perturbación: INICIO_s,DURACION_s,MAGNITUD
python simulacion/simulacion_nj2.py --pico 300,240,150 --compresor 1500,300,1

# Quitar perturbaciones del escenario
python simulacion/simulacion_nj2.py --sin-calor --sin-tension

# Ver todas las opciones
python simulacion/simulacion_nj2.py --help
```

| Perturbación | Opción | Magnitud |
| --- | --- | --- |
| Pico de carga de los servidores | `--pico` | kW de calor adicional |
| Día de calor extremo | `--calor` | % de capacidad que se pierde |
| Detención de un compresor | `--compresor` | Compresores detenidos (1 o 2) |
| Variación de tensión | `--tension` | % de variación (por ejemplo, -10) |

## Modelo y supuestos

- **Proceso:** el agua del evaporador se modela como un sistema de primer orden, τ dθ/dt + θ = θe − K·[Q(t) + dA(t) − dB(t)], con τ = 11,3 s y K = 0,0053 °C/kW.
- **Datos de Trane:** capacidad de 1.055 kW, 3 compresores, 511 L de agua en el evaporador, referencia de 45 °F (2,603 V) y curva del termistor NTC.
- **Valores supuestos:** carga base de 60 %, constante del actuador τa = 30 s, constante del sensor τs = 10 s y período del controlador de 1 s. Las ganancias (Kp = 1.500 %/V, Ki = 40 %/(V·s), Kd = 15.000 %·s/V) se calibraron en la simulación.
- **Integración:** método de Euler con paso de 0,2 s.

## Uso de inteligencia artificial

Claude Fable 5.2 (Anthropic) se utilizó para generar el código de la simulación, y Claude Opus 5.5 para re-redactar los textos del trabajo, con el objetivo de mejorar su redacción.
