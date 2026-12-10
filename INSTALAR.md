# Instalar cortex (instrucciones para el agente)

Este archivo es para el **agente** que instala, no para la persona: sirve para **Claude Code**
(la pestaña Code de la app Claude) y para **Codex** (la app de escritorio de ChatGPT o el CLI).
Alguien te pegó un mensaje pidiéndote que instales cortex en su computador siguiendo esto.
Asume que la persona **no es técnica**: nunca sabe qué es una terminal, Docker ni un archivo
JSON, y no tiene que aprenderlo.

## Antes de empezar: ¿qué agente eres?

Tú sabes qué producto eres. Anótalo en `cortex-instalacion.md` (ver «Reglas») y sigue solo
las partes de tu rama:

- **Claude** si eres Claude Code (de Anthropic). Tus pasos dicen «Rama Claude».
- **Codex** si eres Codex (de OpenAI). Tus pasos dicen «Rama Codex».

**¿Te pidieron conectar otro computador a un cortex que ya existe, o usar cortex desde
varios computadores?** Entonces no instales desde cero: ve directo a la sección «Usar el
mismo cortex desde otro computador (Tailscale)», al final.

Los pasos sin rama (Docker, levantar cortex, configurarlo, Python, el acceso directo) son
iguales para los dos. Abajo, «tu app» es la app donde la persona habla contigo: la app
Claude o la app de ChatGPT (Codex).

## Reglas

- Hazlo tú. Solo pídele algo a la persona cuando de verdad no puedas hacerlo tú: los momentos
  de abajo. Cuando llegue uno, **avísale antes** en una o dos frases simples qué va a ver y
  qué botón apretar, y espera a que te diga que listo.
- Habla en español simple, sin jerga. Cuéntale en una línea qué estás haciendo en cada paso
  («Ahora estoy instalando Docker, el programa donde va a vivir tu memoria»). Las esperas
  largas avísalas («esto tarda unos 5 minutos»).
- No muestres tokens ni contraseñas en tus mensajes. Van a archivos, no al chat.
- No toques nada fuera de: Docker Desktop, Python, el contenedor `cortex`, la carpeta donde
  estás trabajando, un acceso directo en el escritorio (paso 7) y la configuración de tu
  propio agente:
  - Rama Claude: `~/.claude/settings.json`.
  - Rama Codex: `~/.codex/config.toml`, `~/.codex/AGENTS.md`, la variable de entorno
    `CORTEX_MCP_TOKEN` (en Mac: el perfil del shell y un archivo en `~/Library/LaunchAgents/`;
    en Windows: la variable de usuario; en Linux: el perfil del shell).

  No cambies otras configuraciones del sistema.
- **Carpeta de trabajo.** Es la carpeta `cortex` en Documentos (`~/Documents/cortex`; en
  Windows, `%USERPROFILE%\Documents\cortex`). Si no estás trabajando ya en ella (la app de
  Codex, por ejemplo, abre sin elegir carpeta), créala tú y guarda ahí todos los archivos que
  esta guía nombra «en la carpeta de trabajo». Antes de crear nada, mira si ya existe un
  `cortex-instalacion.md` ahí: si existe, es una instalación a medias y sigues desde ese avance.
- Lleva el avance en `cortex-instalacion.md` en la carpeta de trabajo (qué agente eres y qué
  pasos terminaste). Si la persona vuelve después de reiniciar y te dice «continúa», léelo y
  sigue desde ahí.
- Si algo falla dos veces seguidas, no improvises: dile en simple qué pasó y que le escriba a
  quien le pasó estas instrucciones, con el mensaje de error.

### Los momentos de la persona

Coinciden con la infografía que recibió. Los tres primeros son para todos; el 4 y el 5, solo
con Codex.

1. **«¿Quieres permitir que esta aplicación haga cambios en el dispositivo?»** (Windows): que
   apriete **Sí**. En Mac, en cambio, le pide su contraseña del computador.
2. **Reiniciar** (solo Windows, si lo pide la instalación de WSL o Docker): que guarde lo que
   tenga abierto, reinicie, vuelva a abrir tu app, entre a **esta misma conversación** (está
   en la lista de la izquierda) y escriba **continúa**.
3. **Docker Desktop la primera vez**: que acepte la licencia (**Accept**) y que se salte la
   cuenta («Skip» / «Continue without signing in»). Las encuestas también se saltan.
4. **Aprobar el código de ChatGPT** (Rama Codex, paso 6): que abra un link, entre con su
   cuenta de ChatGPT y escriba un código que tú le das. Así las rutinas nocturnas de cortex
   usan su suscripción.
5. **Aprobar el permiso de cortex en Codex** (Rama Codex, al final): en la conversación nueva,
   Codex le avisa que hay un hook nuevo para revisar; que lo revise y lo apruebe. Es el que
   carga el mapa de su memoria al empezar cada conversación.

## Pasos

Antes de empezar, detecta el sistema operativo y qué shell tienes (en Windows puede ser Git
Bash o PowerShell; Codex en Windows usa PowerShell). Los comandos de abajo son de referencia:
adáptalos a tu shell.

### 1. Docker Desktop

Revisa si ya está: `docker version`. Si responde con «Server», salta al paso 2.

**Windows**

1. Revisa WSL con `wsl --status`. Si no está instalado, instálalo con
   `wsl --install --no-distribution` (momento 1, y casi seguro momento 2 después).
2. Instala Docker Desktop:
   `winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements`
   (momento 1). Si `winget` no existe, descarga el instalador oficial de
   https://www.docker.com/products/docker-desktop/ y ábrelo.
3. Si el instalador pide reiniciar: momento 2.

**Mac**: `brew install --cask docker` si hay Homebrew; si no, el `.dmg` oficial (Apple
Silicon o Intel según `uname -m`) y arrástralo a Aplicaciones (momento 1).

Abre Docker Desktop (Windows: `"C:\Program Files\Docker\Docker\Docker Desktop.exe"`; Mac:
`open -a Docker`) y avisa del momento 3. Espera hasta que `docker info` responda sin error
(puede tardar 1 a 3 minutos la primera vez; reintenta cada 10 segundos, hasta 5 minutos).

Deja Docker arrancando solo al prender el computador: en Docker Desktop es «Start Docker
Desktop when you sign in to your computer» (Settings → General), que viene activo por
defecto. Verifícalo; si no puedes, dile a la persona dónde está y que lo marque.

### 2. Levantar cortex

Primero baja el perfil de seguridad del contenedor a la carpeta de trabajo. Le permite a
Codex, dentro del contenedor, encerrarse en modo de solo lectura mientras ordena la memoria:

```
curl -fsSL -o seccomp-cortex.json https://raw.githubusercontent.com/paguzma/cortex/main/docker/seccomp-cortex.json
```

(En PowerShell usa `curl.exe`.) Luego levanta cortex, con la **ruta completa** de ese archivo:

```
docker run -d --name cortex --restart unless-stopped --security-opt seccomp=<ruta completa a seccomp-cortex.json> -p 127.0.0.1:8700:8700 -v cortex-data:/data ghcr.io/paguzma/cortex:latest
```

- Si el perfil no baja: en la Rama Claude levanta cortex igual, sin `--security-opt` (solo lo
  necesitan las rutinas con Codex). En la Rama Codex no sigas: es un caso de «falla dos
  veces».
- Si ya existe un contenedor `cortex` (por un intento anterior), no lo borres: si está
  detenido, `docker start cortex`; si está corriendo, sigue. Única excepción, en la Rama
  Codex: si `docker inspect -f "{{.HostConfig.SecurityOpt}}" cortex` no muestra `seccomp`,
  recréalo con `docker rm -f cortex` y el `docker run` de arriba. La memoria vive en el
  volumen `cortex-data`, que no se borra.
- Publica **solo** en `127.0.0.1`: así nadie más de la red llega a la memoria.
- Bajar la imagen tarda unos minutos.

Espera a que responda `http://127.0.0.1:8700/setup/login` (por ejemplo con
`curl -fsS -o /dev/null http://127.0.0.1:8700/setup/login`; en PowerShell usa `curl.exe`).
Reintenta cada 5 segundos, hasta 3 minutos. Después espera también a la memoria, que
arranca unos segundos más tarde: `docker exec cortex curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8766/mcp`
tiene que dar un código distinto de `000`.

### 3. Configurarlo

Averigua la zona horaria del computador y conviértela a formato IANA (en Windows,
`tzutil /g` da el nombre de Windows: «Pacific SA Standard Time» es `America/Santiago`; en
Mac, `readlink /etc/localtime`). Luego, con `<agente>` = `claude` o `codex` según tu rama:

```
docker exec cortex cortex-quickstart --timezone <zona IANA> --base-url http://127.0.0.1:8700 --agent <agente>
```

Guarda la salida directamente en `cortex-quickstart.json` en la carpeta de trabajo, sin
mostrarla. Es un JSON con:

- `admin_password`: la contraseña de la página de administración. Escríbela en
  `cortex-admin.txt` en la carpeta de trabajo, junto con la dirección `setup_url`, en dos
  líneas claras para una persona. Es `null` si cortex ya estaba configurado: entonces ese
  archivo ya debería existir de antes.
- Rama Claude: `settings`, el bloque para conectar Claude Code.
- Rama Codex: `config_toml` (bloque para `~/.codex/config.toml`), `env.CORTEX_MCP_TOKEN`
  (el token de la memoria), `marketplace_url` (lleva un token), `plugins` (los dos plugins)
  y `agents_md` (bloque para `~/.codex/AGENTS.md`).

Si el comando sale con código 75, cortex todavía está arrancando: espera 10 segundos y
reintenta.

### 4. Conectar tu agente

#### Rama Claude

1. Lee `~/.claude/settings.json` (en Windows, `%USERPROFILE%\.claude\settings.json`). Si
   existe, cópialo antes a `settings.json.antes-de-cortex` en esa misma carpeta.
2. **Fusiona** el bloque `settings` sin borrar lo que ya haya: agrega
   `env.CORTEX_MCP_TOKEN`, la entrada `cortex` de `extraKnownMarketplaces` y las dos de
   `enabledPlugins`. Si el archivo no existe, créalo con ese bloque. Valida que quede un JSON
   correcto.
3. Instala los plugins. Primero registra el marketplace con la URL de
   `settings.extraKnownMarketplaces.cortex.source.url` (lleva un token: no la muestres):
   `claude plugin marketplace add "<esa URL>"`. Después
   `claude plugin install cortex@cortex` y `claude plugin install my-skills@cortex`.
   Si el comando `claude` no está disponible en tu shell, sigue: al final le pedirás a la
   persona que los instale (paso 7).
4. Borra `cortex-quickstart.json`: tiene los tokens y ya están en `settings.json`.

#### Rama Codex

La carpeta de Codex es `~/.codex` (en Windows, `%USERPROFILE%\.codex`), o la que diga la
variable `CODEX_HOME` si existe. La app, el CLI y la extensión la comparten.

1. **`config.toml`**. Si `~/.codex/config.toml` existe, cópialo antes a
   `config.toml.antes-de-cortex` en esa misma carpeta. **Fusiona** el bloque `config_toml`
   sin borrar lo que ya haya: si ya existe una tabla `[mcp_servers.cortex]` o
   `[plugins."cortex@cortex"]` / `[plugins."my-skills@cortex"]`, reemplaza **solo esas
   tablas**; las demás claves quedan como estaban. Si el archivo no existe, créalo con el
   bloque. Valida que quede un TOML correcto (por ejemplo con `tomllib` de Python 3.11+, si
   hay). El bloque no lleva tokens: la memoria lee el token de la variable de entorno.
2. **La variable `CORTEX_MCP_TOKEN`** con el valor de `env.CORTEX_MCP_TOKEN`. Tiene que quedar
   en el entorno con que arranca Codex, también después de reiniciar el computador. Si ya
   hay una línea o un valor anterior de esa variable, reemplázalo en vez de agregar otro.
   - **Mac**: agrega `export CORTEX_MCP_TOKEN="<token>"` al perfil del shell de la persona
     (`~/.zshrc`; si su shell es bash, `~/.bash_profile`). Para la app, que no lee ese
     perfil, crea `~/Library/LaunchAgents/local.cortex.mcp-token.plist`: un LaunchAgent con
     `Label` = `local.cortex.mcp-token`, `RunAtLoad` = `true` y `ProgramArguments` =
     `/bin/launchctl`, `setenv`, `CORTEX_MCP_TOKEN`, `<token>`. Déjalo con permisos `600`
     y cárgalo ya: `launchctl bootstrap gui/$(id -u) <ese plist>` (si ya estaba cargado,
     antes `launchctl bootout gui/$(id -u) <ese plist>`). Comprueba con
     `launchctl getenv CORTEX_MCP_TOKEN` que la variable quedó (sin mostrar el valor).
     `launchctl setenv` solo se pierde al reiniciar; el LaunchAgent lo repite en cada inicio
     de sesión.
   - **Windows**: `setx CORTEX_MCP_TOKEN "<token>"` (variable de usuario, sin `/M`).
   - **Linux**: agrega el `export` a `~/.bashrc` (o al perfil del shell que use).

   Las apps que ya están abiertas no ven la variable nueva: por eso al final la persona
   cierra tu app por completo y la vuelve a abrir (paso 7).
3. **Los plugins**. Registra el marketplace con `marketplace_url` (lleva un token: no la
   muestres): `codex plugin marketplace add "<marketplace_url>"`. Después instala los dos
   de `plugins`: `codex plugin add cortex@cortex` y `codex plugin add my-skills@cortex`. Si
   el comando `codex` no está disponible en tu shell, o falla, sigue: al final le pedirás a
   la persona que los instale (paso 7).
4. **Las instrucciones base**. Agrega el bloque `agents_md` a `~/.codex/AGENTS.md` (créalo
   si no existe). Si ya hay un bloque entre `<!-- cortex:start -->` y `<!-- cortex:end -->`,
   reemplaza solo ese tramo; así volver a instalar no lo duplica.
5. Borra `cortex-quickstart.json`: tiene los tokens y ya están donde tienen que estar.

### 5. Python (solo Windows, para el mapa de la memoria)

Al abrir cada conversación, el plugin carga un mapa de la memoria con un script de Python.
Si `py -3 --version` falla, instala Python:
`winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements`
(momento 1). Si no se puede, sigue igual: la memoria funciona sin el mapa.

### 6. Rutinas con Codex (solo Rama Codex, obligatorio)

**No lo saltes.** Sin este paso la memoria funciona, pero nadie la ordena de noche. Solo se
salta si la persona tiene el plan gratis de ChatGPT (punto 1), y en ese caso se anota así en
`cortex-instalacion.md`.

Las rutinas de mantenimiento nocturno (ordenan y limpian la memoria) corren dentro del
contenedor con Codex y la cuenta de ChatGPT de la persona. Necesitan **ChatGPT Plus o
superior**; con el plan gratis no corren. (Otra opción, para quien tenga una API key de
OpenAI, es cargar `CODEX_API_KEY` en la página de administración; cobra por uso.)

1. Pregúntale si su cuenta de ChatGPT es **Plus, Pro, Business o superior**. Si dice que es
   la gratis o no sabe, salta este paso: las rutinas quedan apagadas y se activan después.
2. Antes del momento 4, pídele que active el inicio de sesión con código. **Es en la web de
   ChatGPT, no en la app de Codex** (la configuración de la app no tiene esa opción). Dáselo
   así, un paso por línea:
   1. Abre **https://chatgpt.com** en tu navegador (Chrome, Safari…), con la misma cuenta.
   2. Abajo a la izquierda, haz clic en **tu nombre**.
   3. Haz clic en **Configuración** (en inglés, *Settings*).
   4. En el menú de la izquierda, haz clic en **Seguridad e inicio de sesión** (*Security and
      login*).
   5. Baja hasta el final de la página, a la sección **Seguridad de apps** (*App security*).
   6. Enciende el interruptor **«Activar el inicio de sesión con código de dispositivo para
      Codex…»** (*Enable device code sign-in for Codex, Excel, PowerPoint, and Word*).

   Si su cuenta es de un espacio de trabajo (Team o Business), esa opción la activa el
   administrador. Recuérdale que **nunca le pase ese código a nadie**. Espera a que te diga que
   listo.
3. Arranca el login dentro del contenedor, en segundo plano:

   ```
   docker exec -d cortex sh -c 'mkdir -p /data/config/codex && CODEX_HOME=/data/config/codex codex login --device-auth -c cli_auth_credentials_store="file" > /tmp/codex-login.log 2>&1'
   ```

   A los pocos segundos lee `docker exec cortex cat /tmp/codex-login.log`: trae un link
   (`https://auth.openai.com/codex/device`) y un código de un solo uso (dura 15 minutos).
   Ignora los colores de la terminal que vengan en el texto.
4. **Momento 4**: dale el link y el código en palabras simples («Abre este link, entra con tu
   cuenta de ChatGPT y escribe este código: ABCD-1234. Es para que las rutinas de cortex usen
   tu cuenta»). Este código **sí** se lo muestras: es para ella y vence solo. Espera.
5. Comprueba cada 10 segundos, hasta 15 minutos:
   `docker exec cortex sh -c 'CODEX_HOME=/data/config/codex codex login status'` tiene que
   dejar de decir «Not logged in» y salir con código 0. Si el código venció, repite desde 3.
   Si dice que el login por código no está habilitado, vuelve a 2.
6. Deja Codex como agente de las rutinas de esta instancia:

   ```
   docker exec cortex python3 -c "from cortex import config; c = config.load(); c.setdefault('agent', {})['name'] = 'codex'; config.save(c)"
   ```

   (Todavía no hay una opción de `cortex-quickstart` para esto; en la página de
   administración es el paso «Agent».)
7. Anota en `cortex-instalacion.md` que las rutinas quedaron con Codex.

### 7. Terminar

Antes de seguir, revisa `cortex-instalacion.md`: en la Rama Codex, el paso 6 tiene que figurar
como hecho o como saltado por plan gratis. Si no está, vuelve al paso 6.

1. Crea en el escritorio un acceso directo **«Mi cerebro (cortex)»** al panel
   `http://127.0.0.1:8700/os/` (el puerto que usaste). En Windows es un archivo
   `Mi cerebro (cortex).url` con `[InternetShortcut]` y `URL=…`; búscale el escritorio real
   con `[Environment]::GetFolderPath("Desktop")`, que puede estar dentro de OneDrive. En Mac,
   un `.webloc`. Es lo único que creas fuera de las rutas permitidas arriba.
2. Abre el panel en su navegador (`start` en Windows, `open` en Mac) para que lo vea.
3. Marca la instalación como terminada en `cortex-instalacion.md`.
4. Explícale a la persona, en simple:
   - Que el panel que acaba de abrirse es **su cerebro visto desde afuera**: cada nota es un
     punto, se ordenan por temas y se iluminan cuando su agente lee o escribe. Entra con la
     contraseña de `cortex-admin.txt` y lo vuelve a abrir con el acceso directo del escritorio.
     Es solo para mirar; la memoria se usa conversando contigo.
   - Rama Claude: que ya está. Que abra una **conversación nueva** en Code (las conexiones se
     cargan al empezar una conversación).
   - Rama Codex: que **cierre la app por completo** (en Mac, menú de la app → Salir, o
     Cmd+Q; en Windows, también desde el ícono junto al reloj si queda ahí) y la vuelva a
     abrir, para que vea la conexión nueva. Después, que abra una **conversación nueva de
     Codex** (no hace falta elegir carpeta).
   - Rama Codex, momento 5: en esa conversación nueva Codex le va a avisar que hay un hook
     para revisar (en la app, un aviso **Review hooks** junto al cuadro de texto, o en
     Configuración → Hooks). Que lo abra, vea que es el de **cortex** y lo apruebe.
   - Si no pudiste instalar los plugins en el paso 4:
     - Rama Claude: que en esa conversación nueva escriba `/plugin install cortex@cortex`,
       Enter, y luego `/plugin install my-skills@cortex`. Si dice que no encuentra el
       marketplace, que escriba `/plugin` y elija el marketplace `cortex` de la lista.
     - Rama Codex: que abra **Plugins** en la app (en el CLI, escribiendo `/plugins`), busque
       el marketplace **cortex** e instale **cortex** y **my-skills**. Después, otra
       conversación nueva.
   - La prueba: en esa conversación, «Recuerda que mi comida favorita es la pizza»; luego, en
     otra conversación nueva, «¿Cuál es mi comida favorita?».
   - Que su memoria vive en su computador y funciona mientras Docker Desktop esté abierto.
   - Que en `cortex-admin.txt` (dile en qué carpeta) quedó la contraseña de la página de
     administración: que no la borre ni la comparta.
   - Rama Claude: que las rutinas de mantenimiento nocturno (ordenan la memoria con Claude)
     quedan apagadas; se activan después en la página de administración con un token de
     `claude setup-token`, si algún día quiere.
   - Rama Codex: si hiciste el paso 6, que las rutinas nocturnas ordenan su memoria con su
     cuenta de ChatGPT; si no, que quedan apagadas y se activan después en la página de
     administración (paso «Agent»).

## Usar el mismo cortex desde otro computador (Tailscale)

Para cuando la persona quiere **una sola memoria** usada desde varios computadores (por
ejemplo, cortex en el PC de la oficina y su agente también en el laptop de la casa). cortex
sigue viviendo en **un** computador, el **anfitrión**; los demás solo conectan su agente.
No se instala Docker ni cortex en los otros.

Se hace con **Tailscale**, una red privada entre los computadores de la persona: cortex queda
alcanzable desde sus equipos, con HTTPS, y **no** queda abierto a internet. No uses otra
forma de exponerlo (abrir puertos en el router, publicar en `0.0.0.0`, túneles públicos):
si la persona lo pide, explícale que dejaría su memoria protegida solo por un token y que le
escriba a quien le pasó estas instrucciones.

Elige como anfitrión el computador que más tiempo pasa prendido: ahí corren las rutinas
nocturnas. Si es un computador de la empresa, avísale en simple que su memoria queda en el
disco de ese equipo, y que la red de la empresa podría bloquear Tailscale.

Lleva el avance en `cortex-instalacion.md`, como en la instalación normal, anotando en qué
computador estás (anfitrión u otro). En esta sección, además de lo permitido en «Reglas»,
puedes instalar y usar Tailscale.

### A. En el anfitrión (donde ya corre cortex)

Si cortex todavía no está instalado ahí, haz primero la instalación normal (pasos 1 a 7).

1. **Instala Tailscale** (si ya está instalado y con la sesión iniciada, sigue al paso 2)
   desde `https://tailscale.com/download` (en Windows,
   `winget install --id tailscale.tailscale -e`; en Mac, la app de la Mac App Store o
   `brew install --cask tailscale`). Momento de la persona: avísale que se abrirá Tailscale
   para que **inicie sesión** (con Google, Microsoft o Apple, la cuenta que quiera); en todos
   sus computadores tiene que usar **la misma cuenta**. En Mac, además, macOS le pedirá
   **permitir la configuración de VPN**: que apriete **Permitir**.
2. **Publica cortex en su red privada**:
   ```
   tailscale serve --bg 8700
   ```
   (en Mac, si el comando `tailscale` no existe, usa
   `/Applications/Tailscale.app/Contents/MacOS/Tailscale`). La primera vez puede responder
   que HTTPS o Serve no están activados en su red, con un link: momento de la persona,
   que lo abra, inicie sesión si lo pide y apriete **Enable**; luego repite el comando.
   El contenedor **sigue publicado solo en `127.0.0.1`**: no lo recrees ni cambies el
   `docker run`.
3. **Averigua la dirección**: `tailscale status --json`, campo `Self.DNSName`, sin el punto
   final (algo como `pc-oficina.tail1234.ts.net`). La **dirección de cortex** es
   `https://<ese nombre>`. Compruébala con `curl -fsS -o /dev/null https://<nombre>/setup/login`
   (en PowerShell, `curl.exe`); la primera vez puede tardar hasta un minuto mientras se crea
   el certificado.
4. **Cambia la dirección de cortex** y reconecta tu propio agente con ella:
   ```
   docker exec cortex cortex-quickstart --base-url https://<nombre> --agent <agente>
   ```
   Guarda la salida en `cortex-quickstart.json` en la carpeta de trabajo, sin mostrarla, y
   repite el paso 4 de tu rama («Conectar tu agente») con ella: reemplaza la configuración
   que apuntaba a `127.0.0.1`. En la Rama Claude, si el marketplace `cortex` ya estaba
   registrado, quítalo antes (`claude plugin marketplace remove cortex`) y vuelve a
   agregarlo con la URL nueva; en la Rama Codex, lo mismo con
   `codex plugin marketplace remove cortex`. El token de la memoria no cambia.
5. **Prepara la conexión para el otro computador**. Pregúntale a la persona qué agente usa
   allá (Claude o Codex) y corre de nuevo, sin mostrar la salida:
   ```
   docker exec cortex cortex-quickstart --agent <agente del otro computador>
   ```
   Guárdala en `cortex-conexion.json` en la carpeta de trabajo. **Lleva los tokens**: es la
   llave de su memoria.
6. **Mándala al otro computador con Taildrop** (el envío de archivos de Tailscale, cifrado
   y solo entre sus equipos). Cuando el otro computador ya tenga Tailscale con la misma
   cuenta (si todavía no, dile a la persona que lo instale allá primero, y espera):
   `tailscale status` lista sus equipos; luego
   ```
   tailscale file cp cortex-conexion.json <nombre del otro computador>:
   ```
   y borra `cortex-conexion.json` de aquí. El otro computador tiene que estar **prendido y
   con Tailscale conectado** en ese momento (puede estar en otra casa: no importa dónde).
   Si `tailscale status` lo muestra como `offline`, dile a la persona que lo prenda o que lo
   deje prendido la próxima vez, y deja `cortex-conexion.json` en la carpeta de trabajo para
   mandarlo cuando vuelva a pedírtelo. Si Taildrop no funciona, no lo mandes por correo
   ni por chat: que la persona lo copie con un pendrive y lo borre después.
7. Dile a la persona que **este computador tiene que quedar prendido** (y sin suspenderse)
   para que los otros lleguen a su memoria y para que las rutinas corran de noche. Si se
   apaga, nada se pierde: las rutinas se ponen al día cuando vuelve a prenderse.

### B. En el otro computador

Aquí **no** se instala Docker ni cortex. Sigue las mismas «Reglas» de arriba (carpeta de
trabajo, avance, no mostrar tokens).

0. **Si este computador ya tenía su propio cortex** (`docker ps -a` muestra un contenedor
   `cortex`), respáldalo y desinstálalo, para que no queden dos memorias:
   1. Si el contenedor está detenido, `docker start cortex`. Copia sus notas a la carpeta de
      trabajo: `docker cp cortex:/data/vault "<carpeta de trabajo>/respaldo-cortex-<fecha de hoy>"`.
      Comprueba que la copia tenga archivos `.md`. Si falla, no sigas con lo de abajo: es un
      caso de «falla dos veces».
   2. `docker rm -f cortex`.
   3. Dile a la persona en simple que respaldaste sus notas viejas en esa carpeta y
      **pregúntale** si puedes borrar para siempre la memoria vieja de este computador. Solo
      si dice que sí: `docker volume rm cortex-data`.
   4. Borra el acceso directo «Mi cerebro (cortex)» del escritorio (en el paso 5 creas el
      nuevo) y el archivo `cortex-admin.txt` de la carpeta de trabajo, que era de la
      memoria vieja.
   5. Docker Desktop ya no hace falta aquí: pregúntale si quiere que lo desinstales; si no
      sabe, déjalo.

   La configuración de tu agente no la toques ahora: el paso 4 la reemplaza. Si la persona
   quiere pasar algo de las notas viejas a la memoria nueva, hazlo al final, nota por nota,
   con las tools de la memoria y siguiendo su `SCHEMA.md`.
1. **Instala Tailscale** e inicia sesión con **la misma cuenta** que en el anfitrión (mismo
   momento de la persona que en A.1). Si ya está instalado y con esa cuenta, sigue.
2. **Recibe el archivo**: Taildrop lo deja en la carpeta **Descargas** (en Mac puede pedir
   aceptarlo en el menú de Tailscale; en Windows, también aparece en el ícono de Tailscale
   junto al reloj). Muévelo a la carpeta de trabajo como `cortex-quickstart.json`. Si no
   llegó, en Linux recíbelo con `tailscale file get <carpeta de trabajo>`. Si no está en
   ningún lado, se mandó con este computador apagado: dile a la persona que, la próxima vez
   que esté en el anfitrión, le pida a su agente «manda la conexión de cortex a mi otro
   computador» con este prendido.
3. Comprueba que llegas a cortex: con la dirección de `setup_url` del archivo (sin el
   `/setup`), `curl -fsS -o /dev/null <dirección>/setup/login`. Si falla, el anfitrión está
   apagado o sin Tailscale: díselo a la persona.
4. **Conecta tu agente**: haz el paso 4 de tu rama («Conectar tu agente») con ese archivo.
   Al terminar, ese paso borra `cortex-quickstart.json`.
5. **Termina** como en el paso 7, con estas diferencias:
   - El acceso directo «Mi cerebro (cortex)» apunta a `<dirección>/os/`.
   - La contraseña de la página de administración es la de `cortex-admin.txt` **en el
     anfitrión**: díselo así.
   - No hay rutinas que configurar aquí: corren en el anfitrión. Salta el paso 6.
   - Explícale que esta memoria es **la misma** que en el otro computador: lo que guarde aquí
     lo ve allá. Para la prueba, que le pregunte a su agente algo que ya le haya contado en
     el otro computador.
   - Que funciona mientras el anfitrión esté prendido y los dos computadores tengan
     Tailscale conectado.

## Si algo sale mal

- **`docker info` nunca responde**: Docker Desktop sigue arrancando o le falta WSL. Abre
  Docker Desktop y mira qué muestra; si pide actualizar WSL, `wsl --update` (momento 1).
- **No baja la imagen** (`denied` o `not found`): sin internet, o la imagen todavía no es
  pública. No sigas: avísale a la persona que le escriba a quien le pasó esto.
- **El puerto 8700 está ocupado**: usa otro (`-p 127.0.0.1:8701:8700`) y pasa
  `--base-url http://127.0.0.1:8701` a `cortex-quickstart`.
- **Rama Codex, la memoria no aparece en la conversación nueva**: casi siempre es la
  variable `CORTEX_MCP_TOKEN`, que la app no ve. Revisa que esté (Mac:
  `launchctl getenv CORTEX_MCP_TOKEN`; Windows: `[Environment]::GetEnvironmentVariable("CORTEX_MCP_TOKEN", "User")`)
  sin mostrar el valor, y que la persona haya cerrado la app por completo antes de abrirla.
- **Ver los logs**: `docker logs --tail 80 cortex`.
