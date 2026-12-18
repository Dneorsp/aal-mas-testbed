# Guía de la prueba P2 en equipos Linux (fases A y B)

P2 lleva la arquitectura a una red real. Todos los equipos son Linux y cada paso tiene un script en `scripts/linux/` que registra su salida en un archivo `corrida_<script>_<fecha>.txt`. Los scripts instalan lo que falte y despliegan solos: Docker en los equipos Linux Mint y Podman en el servidor, que ya lo tiene (no se le instala Docker).

## Equipos y papeles

| Equipo | Hardware | Sistema | Fase A | Fase B |
|---|---|---|---|---|
| Núcleo local | Intel Core i5 de 4.ª generación | Linux Mint (Docker) | Núcleo | No participa |
| Linux 1 | Intel Core i5 de 4.ª generación | Linux Mint (Docker) | Borde | Borde |
| Linux 2 | Intel Core i5 de 4.ª generación | Linux Mint (Docker) | Hogar simulado | Hogar simulado |
| Servidor remoto | Acer Aspire XC-830, Intel Celeron J4125, 8 GB | Ubuntu (Podman) | No participa | Núcleo (túnel de Cloudflare) |

Los equipos de la fase A van por cable al mismo router. Tiempo estimado: 30 min de preparación, 30 min de la fase A y 40 min de la fase B.

## 1. Preparación (una vez en cada equipo)

1. Copia el repositorio a cada equipo, por ejemplo en `~/testbed`, y abre una terminal ahí.
2. Corre la preparación con el papel del equipo:
   ```
   bash scripts/linux/preparar_equipo.sh nucleo      # en el núcleo local
   bash scripts/linux/preparar_equipo.sh borde       # en Linux 1
   bash scripts/linux/preparar_equipo.sh hogar       # en Linux 2
   bash scripts/linux/preparar_equipo.sh servidor    # en el servidor
   ```
   El script, sin preguntar:
   - instala Docker y `docker compose` si faltan (en el servidor usa Podman y, si falta, instala `podman-compose`); hasta que cierres sesión y vuelvas a entrar usa `sudo docker`, así que no hace falta reiniciar la sesión;
   - instala cloudflared (borde y hogar) y zip;
   - descarga y construye las imágenes del papel del equipo;
   - pone la suspensión por inactividad en «Nunca» (Cinnamon o GNOME);
   - en el borde y el hogar, si `ufw` está activo, permite que los contenedores lleguen a los túneles de la fase B (puertos 11883 y 15432);
   - registra las características del equipo en `specs_<papel>.txt`.

   Al final debe decir `Listo: equipo preparado como '<papel>'` y la IP del equipo.
3. Este paso es opcional: los scripts de cada fase instalan lo que falte y registran las características si no se hizo antes.
4. **No pongas `sudo` delante de los scripts.** Cuando hace falta, ellos mismos lo piden. Con `sudo` delante, en el servidor P2 queda en el Podman de root, separado de la red del túnel, y los archivos de `~/testbed` quedan a nombre de root.
5. Para forzar el motor: `MOTOR_P2=podman bash scripts/linux/...` o `MOTOR_P2=docker ...`.

## 2. Fase A: red local (en este orden)

Anota la dirección IP que imprime cada script.

```
bash scripts/linux/p2a_nucleo.sh                          # en el núcleo local
bash scripts/linux/p2a_borde.sh IP_DEL_NUCLEO             # en Linux 1
bash scripts/linux/p2a_hogar.sh IP_DEL_BORDE IP_DEL_NUCLEO  # en Linux 2 (unos 30 min)
```

El script del hogar comprueba antes los puertos del núcleo (1883, 1885 y 5432) y del borde (1883 y 7000). La primera línea de la prueba debe decir `link state: up`, y cada corrida muestra algo como `alerts 40/40, stored 2300/2300`. Son 50 corridas (5 condiciones × 10). Resultados: `results/P2A`.

Al terminar:

```
bash scripts/linux/p2_bajar.sh nucleo    # en el núcleo local
bash scripts/linux/p2_bajar.sh borde     # en Linux 1
```

## 3. Fase B: núcleo en el servidor remoto

1. En el servidor, corre primero `bash scripts/linux/p2b_servidor.sh`. Si existe la red del contenedor del túnel (`isolated_cf_net`, o la que indiques con `CF_NET=`), une `db` y `core-broker` a ella con los nombres `p2-db` y `p2-mqtt` (`deploy/p2/compose-core-cf.yml`). Al final imprime las rutas que hay que crear.
2. En Cloudflare (*Zero Trust → Networks → Tunnels*, el túnel de `tunnel_cf`, *Public Hostname*), crea dos rutas de tipo **TCP**:
   - `mqtt-tesis.TUDOMINIO` → `tcp://p2-mqtt:1883`
   - `db-tesis.TUDOMINIO` → `tcp://p2-db:5432`

   Si no existe la red del túnel, usa la IP del servidor que imprime el script. Protege los dos nombres con una aplicación de Cloudflare Access (solo tu correo) y bórralos al terminar.
3. Inicia sesión antes de las corridas: en el borde `cloudflared access login https://mqtt-tesis.TUDOMINIO`, y en el hogar ese mismo comando y también con `db-tesis`.
4. En orden:
   ```
   bash scripts/linux/p2b_servidor.sh                       # en el servidor
   bash scripts/linux/p2b_borde.sh TUDOMINIO                # en Linux 1
   bash scripts/linux/p2b_hogar.sh IP_DEL_BORDE TUDOMINIO   # en Linux 2 (unos 40 min)
   ```
   Los scripts abren los túneles de `cloudflared` en segundo plano. Si la política de Access pide iniciar sesión, el enlace aparece en `cloudflared_11883.log` o `cloudflared_15432.log`. El script del hogar mide primero el tiempo de ida y vuelta al servidor (100 mensajes, `results/RTT/rtt_mqtt_*.json`) y después corre las 50 corridas (`results/P2B`).
5. Al terminar:
   ```
   bash scripts/linux/p2_bajar.sh borde      # en Linux 1
   bash scripts/linux/p2_bajar.sh servidor   # en el servidor
   ```

## 4. Entregar los resultados

Copia `specs_nucleo.txt`, `specs_borde.txt` y `specs_servidor.txt` a la carpeta del repositorio en Linux 2 y ejecuta ahí:

```
bash scripts/linux/p2_empaquetar.sh
```

Se genera `resultados_P2.zip` con `results/P2A`, `results/P2B`, `results/RTT/rtt_mqtt_*.json`, las cuatro especificaciones y los registros de las corridas. Agrega una nota con la forma en que están conectados los equipos.

## 5. Comandos equivalentes sin scripts

| Equipo | Fase A | Fase B |
|---|---|---|
| Núcleo / servidor | `docker compose -f deploy/p2/compose-core.yml up -d --build` | en el servidor: `podman-compose -f deploy/p2/compose-core.yml up -d --build` |
| Borde | `CORE_IP=IP docker compose -f deploy/p2/compose-edge.yml up -d --build` | `cloudflared access tcp --hostname mqtt-tesis.TUDOMINIO --url 0.0.0.0:11883` y `docker compose -f deploy/p2/compose-edge-cloudflare.yml up -d --build` |
| Hogar | `EDGE_IP=IP CORE_IP=IP docker compose -f deploy/p2/compose-load.yml run --rm loadgen` | túneles a `11883` y `15432`, y `EDGE_IP=IP docker compose -f deploy/p2/compose-load-cloudflare.yml run --rm loadgen` |

## 6. Si algo falla

- **`link state` con error o `connection refused`**: el hogar no llega al puerto 7000 del borde. Revisa la IP y que `core-link` esté en `running` (`docker compose -f deploy/p2/compose-edge.yml ps`).
- **La fase A se queda esperando la base de datos**: el hogar no llega al puerto 5432 del núcleo; revisa que `db` esté en `running`.
- **El borde no conecta con el núcleo**: `docker compose -f deploy/p2/compose-edge.yml logs core-link`; casi siempre es una IP mal escrita o el núcleo sin levantar.
- **`connection refused` hacia `host.docker.internal:11883` o `:15432` en la fase B**: revisa `cloudflared_*.log` y que `preparar_equipo.sh` haya agregado las reglas de `ufw`.
- **`permission denied` al usar `docker`**: los scripts ya usan `sudo docker` en ese caso; para usar `docker` sin sudo, cierra sesión y vuelve a entrar.
- **El hogar se satura con 1 000 sensores**: revisa `docker stats` en otra terminal y anótalo con los resultados.
- **El servidor no responde por el túnel**: en el servidor, `sudo systemctl status cloudflared` y `podman-compose -f deploy/p2/compose-core.yml ps`.
- **Podman: `short-name resolution` o pregunta qué registro usar**: las imágenes ya llevan el nombre completo (`docker.io/...`); revisa que se copió la versión nueva de `deploy/`.
- **Podman: los agentes no encuentran `db` o `core-broker` por nombre**: en Podman 3.x falta el complemento DNS; el script instala `golang-github-containernetworking-plugin-dnsname`. Revisa con `podman --version` y `podman-compose -f deploy/p2/compose-core.yml logs core-supervisor`.
- **Podman: `core-supervisor` se reinicia al principio**: es normal mientras la base termina de iniciar; `levantar_nucleo` espera a `pg_isready` y la política `restart` lo recupera.
- **Servidor: `no such object: p2_db_1` con `podman`, o P2 no aparece en `podman ps`**: se corrió con `sudo` y quedó en el Podman de root. Bájalo con `sudo podman-compose -f deploy/p2/compose-core.yml down`, devuelve la carpeta con `sudo chown -R "$USER:$USER" ~/testbed` y vuelve a correr `bash scripts/linux/p2b_servidor.sh` sin `sudo`.
- **`corrida_...txt: Permiso denegado`**: hay archivos de `~/testbed` a nombre de root. Corre `sudo chown -R "$USER:$USER" ~/testbed`.
- **`RuntimeError: missing networks: default` (podman-compose 1.0.6)**: usa la versión de `deploy/p2/compose-core-cf.yml` que declara `default: {}` en `networks:`.
- **Comprobar que el túnel ve al núcleo**: `podman inspect p2_db_1 p2_core-broker_1 --format '{{.Name}}: {{range $k, $v := .NetworkSettings.Networks}}{{$k}}={{$v.Aliases}} {{end}}'` debe mostrar `isolated_cf_net` con `p2-db` y `p2-mqtt`.
