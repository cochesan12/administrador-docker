# Administrador de contenedores Docker (dockdash)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Licencia](https://img.shields.io/badge/licencia-MIT-0E5A47)

Panel web ligero para administrar Docker: muestra **contenedores**, **imágenes**, **estados**, **consumo de recursos** (CPU, memoria) y **registros**, y permite **iniciar, detener y reiniciar** contenedores. Backend en FastAPI con el SDK oficial de Docker y una interfaz en HTML/CSS/JS puros, sin pasos de compilación.

## Características

- Lista de contenedores con estado (`running`, `exited`, `paused`…), salud (`healthcheck`), imagen y puertos publicados.
- CPU y memoria en tiempo real por contenedor, con cálculo equivalente a `docker stats` (compatible con cgroup v1 y v2).
- Visor de registros con actualización automática cada 2 segundos.
- Acciones `start`, `stop` y `restart`. A propósito **no** incluye eliminar ni ejecutar comandos dentro de contenedores.
- Pestaña de imágenes con etiquetas, ID, tamaño y fecha.
- API REST documentada automáticamente en `/docs`.

## Seguridad

Acceder a Docker equivale a tener privilegios de administrador en el equipo. Por eso:

- Escucha solo en `127.0.0.1` por defecto.
- Para exponerlo en otra interfaz **es obligatorio** definir `DOCKDASH_TOKEN`; si falta, el programa se niega a arrancar. La API exige entonces `Authorization: Bearer <token>` y la interfaz lo solicita al entrar.
- Los identificadores de contenedor se validan y las acciones están limitadas a una lista cerrada.
- Úsalo detrás de HTTPS (un proxy inverso) si lo publicas en una red.

## Arquitectura

```mermaid
flowchart LR
    UI["Interfaz web<br/>HTML + JS"] -- "/api (Bearer token)" --> API["FastAPI<br/>main.py"]
    API --> SVC["service.py<br/>métricas y resúmenes"]
    API -- "SDK de Docker" --> D[("Docker Engine<br/>/var/run/docker.sock")]
```

## Instalación

```bash
git clone https://github.com/cochesan12/administrador-docker.git
cd administrador-docker
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
dockdash                 # http://127.0.0.1:8080
```

Tu usuario debe poder usar Docker (`docker ps` sin `sudo`).

### Con Docker Compose

```bash
export DOCKDASH_TOKEN="$(openssl rand -hex 24)"
docker compose up -d --build     # http://127.0.0.1:8080
```

## API

| Método | Ruta                               | Descripción                                    |
|--------|------------------------------------|------------------------------------------------|
| `GET`  | `/api/info`                        | Versión de Docker y totales                    |
| `GET`  | `/api/containers?all=true`         | Contenedores (todos o solo en ejecución)       |
| `GET`  | `/api/stats`                       | CPU, memoria y red de los contenedores activos |
| `GET`  | `/api/containers/{id}/logs?tail=200` | Últimas líneas del registro                  |
| `POST` | `/api/containers/{id}/{start\|stop\|restart}` | Cambia el estado del contenedor     |
| `GET`  | `/api/images`                      | Imágenes locales                               |

## Pruebas

```bash
pip install -e ".[dev]" && pytest -q
```

Las pruebas usan un cliente Docker simulado: no requieren Docker instalado.

## Estructura

```
dockdash/
├── main.py       # API, autenticación y archivos estáticos
├── service.py    # cálculo de métricas y resúmenes
├── __main__.py   # arranque (uvicorn)
└── static/       # interfaz web
tests/
Dockerfile · docker-compose.yml
```

## Licencia

MIT © 2026 cochesan12
