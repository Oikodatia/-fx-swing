# Señales Forex Swing ($0)

Sistema gratuito que revisa 5 pares cada hora, te manda alertas a Telegram y tiene una app web con las señales, la prueba histórica y una calculadora de lotes.

**Pares:** EUR/USD, GBP/USD, USD/JPY, AUD/USD y USD/MXN, en velas de 4 horas.
**Estrategia:** sigue la tendencia (EMA 50/200) y entra cuando termina un retroceso (RSI 40/60). El stop va a 1.5 ATR y el objetivo a 3 ATR, con riesgo:beneficio 1:2.
**Costo:** $0. Usa datos de Yahoo Finance, GitHub Actions, un bot de Telegram y Streamlit Community Cloud.

> Herramienta educativa, no asesoría financiera. Antes de usar dinero real, prueba al menos 1 mes en una cuenta demo.

## Puesta en marcha (unos 15 minutos)

### 1. Bot de Telegram
1. En Telegram, abre **@BotFather**, escribe `/newbot` y ponle un nombre. Te da un **token**; guárdalo.
2. Abre tu bot nuevo y mándale cualquier mensaje.
3. Abre en el navegador `https://api.telegram.org/bot<TOKEN>/getUpdates`, cambiando `<TOKEN>` por tu token. Busca `"chat":{"id":123456...}`: ese número es tu **chat id**.

### 2. GitHub
1. Sube esta carpeta a un repositorio. Si es público, las Actions son gratis e ilimitadas; si es privado, tienes 2,000 minutos al mes, que alcanzan de sobra.
2. Ve a **Settings → Secrets and variables → Actions → New repository secret** y crea dos secretos:
   - `TELEGRAM_TOKEN` = tu token
   - `TELEGRAM_CHAT_ID` = tu chat id
3. En **Actions → Escaner forex → Run workflow** córrelo una vez a mano para probarlo. Desde ahí corre solo cada hora, de domingo a viernes.

### 3. App web
1. Entra a **share.streamlit.io** con tu cuenta de GitHub.
2. Da clic en **Create app**, elige este repositorio y como archivo principal pon `app.py`.
3. Te da un enlace. Ábrelo en el celular y guárdalo en tu pantalla de inicio.

## Cómo leer la app
- **Acierto histórico %:** qué porcentaje de operaciones ganó en unos 2 años de datos. Con riesgo:beneficio 1:2, un acierto de 35–50% es normal.
- **Factor beneficio:** si es mayor a 1, la estrategia ganó más de lo que perdió. Si un par sale menor a 1, no lo operes.
- **R:** 1R es lo que arriesgas en una operación. Con 1% de riesgo por operación, 1R equivale al 1% de tu cuenta.
- **Tamaño sugerido:** cuántos lotes abrir para arriesgar solo el % que elegiste.

## Ajustes
Los parámetros están en `fx/config.py`: pares, periodos de las medias, RSI y múltiplos de ATR.

## Límites conocidos
- Los datos de Yahoo son gratuitos pero no oficiales y pueden traer unos minutos de retraso. Para swing en 4h no afecta.
- GitHub puede retrasar la revisión programada unos minutos.
- Los resultados históricos no garantizan resultados futuros.
