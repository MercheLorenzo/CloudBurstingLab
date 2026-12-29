# Cloud bursting en directo

**Grupo 3. Universidad de Granada, curso 2026/27.** La vista de aula compara cuatro escenarios y conserva el resultado de cada prueba. La pasarela y los dos servicios HTTP se ejecutan localmente y la segunda ruta ya está preparada. El ensayo no crea infraestructura, no necesita credenciales y no mide la red de un proveedor.

## Arranque recomendado en PowerShell

Extraer el ZIP y abrir una terminal en la carpeta que contiene este archivo. Hace falta Python 3.10 o posterior. El código usa únicamente la biblioteca estándar.

```powershell
py -3 --version
py -3 tests/smoke.py
py -3 iniciar.py
```

Las 23 comprobaciones son opcionales para la clase. El último comando abre [la vista de aula](http://127.0.0.1:8080/aula). Si no se abre una pestaña, entrar en la dirección que aparece en la consola. Para detener el programa se usa Ctrl+C en esa consola.

- Si el comando `py` no existe y Python está instalado, probar `python --version` y `python iniciar.py`. En macOS o Linux, usar `python3 iniciar.py`.
- Si el puerto 8080 está ocupado, ejecutar `py -3 iniciar.py --puerto 8090`. La dirección cambiará a http://127.0.0.1:8090/aula.
- Para dejar el servidor en ejecución sin abrir el navegador, añadir `--sin-abrir`.
- Usar una única pestaña para las pruebas. No iniciar Docker y el lanzador Python en el mismo puerto.
- El lanzador se limita a la interfaz de bucle local. No publicar los controles en Internet.

## Demostración en la diapositiva 10

Dejar la vista de aula abierta antes de empezar. Cambiar a ella con Alt+Tab. Pulsar los botones en orden y esperar a que se vuelvan a habilitar. Los cuatro ensayos seguidos ocuparon unos 27 segundos de ejecución en el equipo de prueba. Se reservan tres minutos para formular la predicción, explicar los cambios y volver al PDF.

| Botón | Tandas | Privada | Pública | HTTP 200 | HTTP 503 |
|---|---:|---:|---:|---:|---:|
| 1. Normal | 1 × 1 | 1 | 0 | 1 | 0 |
| 2. Sin ampliación | 6 × 8 | 18 | 0 | 18 | 30 |
| 3. Con ampliación | 6 × 8 | 18 | 30 | 48 | 0 |
| 4. Sobrecarga | 6 × 16 | 18 | 48 | 66 | 30 |

Son los valores observados con los parámetros predeterminados. La planificación del sistema, el equipo y otros clientes pueden alterar el solapamiento. Las barras representan solicitudes en curso y la tabla cuenta resultados terminados. Un 503 indica que la pasarela no encontró plaza. Un 502 significa que falló la comunicación con el servicio elegido.

Cada botón aplica una configuración, reinicia los contadores de la pasarela y lanza su carga. Las filas anteriores se guardan en la página hasta recargarla. Tras una derivación pública, el indicador espera 4 segundos sin actividad pública y con una petición privada como máximo. La prioridad privada se mantiene durante todo el ensayo. La vista espera a observar el retorno antes de permitir otra prueba. Al terminar el ensayo previo, pulsar **Limpiar vista**.

El enlace **Panel completo** lleva al panel original en la raíz del servidor. Permite generar otras cargas, consultar el histórico y ver eventos individuales. La demo automática de 25 s de ese panel es independiente de los botones de aula.

Si el servidor falla durante la defensa, volver al PDF y usar la tabla de la diapositiva 11, identificándola como un ensayo previo. La diapositiva 12 procede de otro experimento, con cinco repeticiones por condición y una demora pública añadida.

## Reproducción del experimento de la memoria

```powershell
py -3 verificar.py
py -3 medir.py
```

El primer comando comprueba las evidencias suministradas sin lanzar tráfico. El segundo tarda unos dos minutos y crea una carpeta nueva con la fecha y la hora. Para repetir solo una vez, usar `py -3 medir.py --repeticiones 1`. Cada ejecución levanta sus propios procesos locales en puertos libres. Para comprobar los archivos nuevos se puede usar `py -3 verificar.py RUTA_DE_LA_CARPETA`.

- `evidencias/peticiones.csv` recoge condición, repetición, tanda, solicitudes simultáneas, espera del servicio público en milisegundos, identificador de pasarela, código HTTP, destino y duración total en milisegundos desde el cliente.
- `evidencias/resumen.csv` agrupa los valores por condición. Las columnas h200, h503 y h502 son recuentos. Se considera a tiempo una respuesta correcta recibida en 1000 ms o menos. El p95 se calcula por rango más próximo solo sobre las respuestas 200 de cada condición.
- `evidencias/navegador.txt` recoge una ejecución independiente de la vista de aula. Las columnas son tiempo acumulado aproximado en segundos, escenario, tandas, éxitos privados, éxitos públicos, HTTP 200, HTTP 503, HTTP 502 y estado final.
- `evidencias/pruebas.txt` contiene la salida de las 23 comprobaciones de integración.

La última condición eleva la espera pública de 750 a 1050 ms. No se añade una red externa. Cada nueva tanda espera a que termine la anterior, por lo que la cadencia efectiva puede variar. Las latencias exactas cambiarán entre equipos. El laboratorio no incluye creación de instancias ni una base de datos real.

## Opción con Docker Compose

Se conserva la configuración de tres servicios y dos redes del laboratorio de partida. La primera construcción puede necesitar Internet para obtener la imagen. Se comprobó el código con procesos locales y navegador en Linux. Docker Engine no estaba disponible en el entorno de verificación.

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
Start-Process http://127.0.0.1:8080/aula
```

Esperar a que los tres servicios estén sanos. Para cerrar, ejecutar `docker compose down` en la misma carpeta. Conservar los valores de capacidad y tiempo del ejemplo para reproducir los resultados. El archivo `.env.example` solo se usa como referencia para Compose.

## Cambios sobre el laboratorio aportado

Se conserva el panel interactivo y el algoritmo de prioridad privada. Se añaden la vista para proyectar, un lanzador sin Docker, las mediciones de cliente y un verificador. Los documentos antiguos de instalación se sustituyen por esta guía para evitar dos recorridos distintos en la defensa.
