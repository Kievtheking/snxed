#!/usr/bin/env python3
import os
import io
import random
import logging
import requests
import ccxt
import pandas as pd
import mplfinance as mpf
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from pytz import timezone
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv
from flask import Flask
from threading import Thread
import asyncio
import html
import uuid
import json
from pathlib import Path

# ——————————————————————————————
# Configuração e Keep Alive (para Replit)
# ——————————————————————————————
app = Flask(__name__)
@app.route('/')
def home():
    return '🤖 Bot está ativo!'

def keep_alive():
    Thread(
        target=app.run,
        kwargs={'host': '0.0.0.0', 'port': int(os.getenv('PORT', 3000))},
        daemon=True
    ).start()

# ——————————————————————————————
# ENV e Logging
# ——————————————————————————————
load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
tz_sp = timezone("America/Sao_Paulo")  # UTC-3

# ——————————————————————————————
# VARIÁVEIS DE AMBIENTE
# ——————————————————————————————
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
TOKENS = [t.strip() for t in os.getenv('TELEGRAM_BOT_TOKENS', '').split(',') if t.strip()]
CHAT_IDS = [c.strip() for c in os.getenv('TELEGRAM_CHAT_IDS', '').split(',') if c.strip()]
EXPIRY = int(os.getenv('TRADE_EXPIRY', '5'))

if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
    raise RuntimeError('Defina TELEGRAM_TOKEN e TELEGRAM_CHAT_ID no .env para o bot de conteúdo')
if not TOKENS or not CHAT_IDS or len(TOKENS) != len(CHAT_IDS):
    raise RuntimeError('Defina TELEGRAM_BOT_TOKENS e TELEGRAM_CHAT_IDS de mesmo tamanho no .env para sinais')

RESULT_PROVIDER = os.getenv("RESULT_PROVIDER", "none").strip().lower()
TWELVE_DATA_API_KEY = os.getenv("TWELVE_DATA_API_KEY", "").strip()
TWELVE_DATA_API_BASE_URL = os.getenv("TWELVE_DATA_API_BASE_URL", "https://api.twelvedata.com").strip().rstrip("/")
WIN_STICKER = os.getenv("WIN_STICKER", "").strip()
RESULT_FETCH_RETRIES = int(os.getenv("RESULT_FETCH_RETRIES", "4"))
RESULT_FETCH_RETRY_DELAY_SECONDS = int(os.getenv("RESULT_FETCH_RETRY_DELAY_SECONDS", "12"))
RESULT_PRICE_DELAY_SECONDS = int(os.getenv("RESULT_PRICE_DELAY_SECONDS", "5"))
SIGNAL_LINK_URL = os.getenv("SIGNAL_LINK_URL", "https://senalesxclub.com/pocket50").strip()
MINI_COURSE_URL = os.getenv("MINI_COURSE_URL", "https://t.me/c/2079856682/13194").strip()
VIP_BOT_URL = os.getenv("VIP_BOT_URL", "https://t.me/accesosecretvip_bot").strip()
BONUS_CODE = os.getenv("BONUS_CODE", "50START").strip()
SIGNAL_CHART_INTERVAL = os.getenv("SIGNAL_CHART_INTERVAL", "1min").strip()
SIGNAL_CHART_OUTPUTSIZE = int(os.getenv("SIGNAL_CHART_OUTPUTSIZE", "60"))

SIGNAL_SLOTS = [
    (0, 0),
    (1, 0),
    (2, 0),
    (9, 0),
    (10, 15),
    (11, 30),
    (14, 30),
    (15, 45),
    (17, 0),
    (20, 0),
    (21, 0),
    (22, 0),
]
# ——————————————————————————————
# 1. BOT DE CONTEÚDO (Async) – Gráficos, Notícias, Ranking, Alertas...
# ——————————————————————————————
from telegram import Bot as TelegramBot

ASSETS = {
    "BTC/USD": ("kraken", "BTC/USD"),
    "ETH/USD": ("kraken", "ETH/USD"),
    "SOL/USD": ("kraken", "SOL/USD"),
}
exchange_instances = {}

def fetch_ohlcv(exchange_id, symbol, timeframe="1h", limit=50):
    try:
        if exchange_id not in exchange_instances:
            exchange_instances[exchange_id] = getattr(ccxt, exchange_id)({"enableRateLimit": True})
        ex = exchange_instances[exchange_id]
        return ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    except Exception as e:
        logging.warning(f"[fetch_ohlcv] {symbol}: {e}")
        return []

def plot_chart(data, asset_name):
    try:
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","vol"])
        df.index = pd.to_datetime(df["ts"], unit="ms")
        df = df[["open","high","low","close","vol"]]
        buf = io.BytesIO()
        mpf.plot(
            df,
            type="candle",
            style="charles",
            title=asset_name,
            savefig=dict(fname=buf, format="png", dpi=100),
            show_nontrading=True
        )
        buf.seek(0)
        plt.close()
        return buf
    except Exception as e:
        logging.error(f"[plot_chart] {asset_name}: {e}")
        return None

DAILY_INSIGHTS = [
    "🧠 En momentos de baja volatilidad como el actual, los traders impacientes suelen caer en trampas de mercado creadas por instituciones. La clave es mantener la calma, leer el contexto y actuar únicamente cuando la oportunidad es clara y medible. 📉",
"🔍 La presencia de volumen creciente sin avance de precio indica absorción institucional. Es una señal de que el mercado se está preparando para un movimiento fuerte. Quien lo entienda, opera con ventaja frente a la mayoría. 🧲",
"📊 El mercado lateraliza, pero bajo esa calma aparente se esconden intereses institucionales. Mientras la mayoría se frustra por la falta de dirección, los grandes están construyendo posiciones millonarias con estrategia y silencio. 🔇",
"🔥 Zonas técnicas con múltiples rechazos suelen actuar como puntos de control institucional. Si el precio no logra superarlas tras varios intentos, podríamos ver un retroceso significativo. No operes contra las evidencias. 📉",
"⚠️ Alta concentración de órdenes pasivas en un solo nivel puede ser trampa para atraer liquidez. Las instituciones usan estas zonas para inducir errores en los retail. Evalúa siempre si el volumen es reactivo o proactivo. 🔍",
"🧠 El análisis técnico por sí solo no es suficiente en zonas de manipulación. Es necesario integrar volumen, flujo de órdenes y comportamiento institucional. Solo así se construye una visión real del mercado y sus intenciones. 🧭",
"📈 Rupturas que no son confirmadas por el volumen suelen ser falsas. Nunca sigas un movimiento sin verificar si está respaldado por el flujo real del mercado. Operar sin confirmación es dejar tu capital al azar. 🛑",
"📉 La actividad reciente muestra una defensa clara en zonas clave, lo cual podría anticipar un giro estructural. Pero no basta con ver el precio: el contexto es lo que valida la intención. Observa todo, no solo una vela. 🔬",
"💼 El comportamiento de las últimas sesiones demuestra que el smart money está tomando control. Las velas no se mueven solas, son consecuencia de intención y capital. Entiende la narrativa antes de entrar. 📚",
"🔍 Si el precio alcanza una resistencia con poco volumen, probablemente no tenga fuerza para romper. Espera señales más sólidas. Muchas veces, no operar es la mejor operación que puedes hacer. 🧘",
"🛡️ La protección institucional en ciertas zonas es clara: rechazos rápidos, alto volumen y falta de continuación. Esto nos dice que no hay interés en que el precio baje más. Quizás sea momento de observar una reversión. 🔄",
"📊 En mercados sin dirección clara, los errores aumentan. Cada entrada debe tener un motivo técnico, una validación contextual y un plan de salida. La improvisación solo beneficia a las instituciones. 🎯",
"📈 El volumen en aumento y el delta positivo en zonas de soporte validan la hipótesis de absorción. Si el precio comienza a mostrar mínimos más altos, es posible que el impulso esté por activarse. 🧲",
"🧲 Muchos traders se centran solo en los patrones visuales y olvidan que detrás del gráfico hay intención. Las instituciones no operan figuras, operan liquidez. Aprende a ver más allá de las líneas. 👁️",
"📉 Las últimas jornadas han mostrado una intención clara de sacar del mercado a los impacientes. Movimientos erráticos, rupturas falsas y barridas de stops son parte del proceso. El profesional espera su momento. ⏳",
"🚀 Las consolidaciones extensas cerca de una resistencia no son casuales. Pueden ser señales de acumulación antes de una ruptura explosiva. Solo actúa cuando veas volumen acompañando la salida. 🔥",
"⚖️ El delta negativo sostenido mientras el precio no cae indica absorción en zonas vendedoras. Esto suele anticipar un quiebre al alza inesperado para quienes solo observan las velas. 📊",
"🧘 A veces el mejor trade es no hacer nada. En mercados confusos, operar con ansiedad es costoso. Las instituciones esperan, evalúan y ejecutan con precisión. Imitar esa conducta es clave. 🧠",
"📉 Zonas de soporte siendo testeadas una y otra vez debilitan la estructura. Si no hay reacción sólida pronto, el rompimiento puede ser inevitable. El volumen será la clave de confirmación. 🔍",
"📈 El mercado actual está lleno de señales mixtas, pero si analizamos el flujo, podemos ver una leve ventaja compradora. Este tipo de datos no son visibles a simple vista. Se requiere entrenamiento. 📡",
"💣 La falta de continuación en un rompimiento alcista indica falta de convicción. Los profesionales no entran porque 'parece que va a subir'. Ellos exigen confirmaciones múltiples. 🛑",
"🧠 Los stops de los retail suelen estar agrupados en los mismos niveles. Las instituciones lo saben y aprovechan. Si tu stop está donde todos lo ponen, estás regalando dinero. Protégete con criterio. 🛡️",
"📊 El interés abierto en aumento sin avance en el precio es una señal de acumulación. Este tipo de comportamiento suele anteceder a movimientos bruscos. Estar del lado correcto es cuestión de lectura. 📚",
"📉 Cada vela tiene una historia. Si solo ves el color, te estás perdiendo de lo importante: la intención detrás del movimiento. Flujo, volumen, delta… esos son los verdaderos indicadores. 🔍",
"📈 Las zonas donde el precio pasa mucho tiempo suelen ser zonas de decisión institucional. El trader profesional no busca acción, busca ventaja estadística. Y eso requiere paciencia. ⏳",
"🔥 El mercado actual muestra una sobrecarga emocional por parte de los minoristas. Operar con miedo o euforia lleva a errores. Mantén la cabeza fría y sigue el plan, no tus impulsos. 🧘",
"🧲 Si la oferta no logra hacer retroceder el precio, probablemente está siendo absorbida. Este comportamiento es clave para detectar acumulación. No te fíes solo de la dirección. 📉",
"🛑 La manipulación es parte del juego. Pero si entiendes cómo actúan las instituciones, puedes evitar ser la víctima y comenzar a operar con lógica. La clave está en la observación objetiva. 🔍",
"📈 No todo movimiento fuerte es legítimo. La confirmación viene del volumen y la reacción posterior. Si el precio sube pero no hay respaldo, probablemente sea una trampa más. 🧠",
"📉 El retroceso actual podría parecer una oportunidad bajista, pero si analizas el contexto, verás que es más bien una fase de reentrada institucional. No todo lo que baja está débil. 📊",
"⚠️ Las zonas más obvias son también las más manipuladas. Si todos ven el mismo soporte o resistencia, probablemente será utilizado para barrer stops. Piensa diferente al rebaño. 🐑",
"📈 A medida que el precio se acerca a zonas de alto volumen sin rechazo, entendemos que hay aceptación. Eso cambia todo el contexto técnico. El profesional adapta su visión. 🧠",
"💼 La combinación de contexto técnico, volumen creciente y reacción rápida es una fórmula clásica para anticipar rompimientos. No subestimes el poder de la confluence. 🎯",
"🔍 Cuando el precio se mueve poco pero el volumen es alto, algo se está cocinando. Este tipo de comportamiento sugiere reposicionamiento institucional. No es momento de distraerse. 🔎",
"🧠 El profesional no busca predecir el mercado. Su ventaja está en reaccionar con base a datos, contexto y disciplina. Adivinar es un lujo que solo se permite el trader amateur. 🎓",
"📊 El flujo institucional es sutil, pero consistente. Absorción lenta, movimiento técnico limpio, y confirmaciones claras. No te dejes llevar por la velocidad: busca calidad. ⚖️",
"🛡️ Cada vez que ves una vela grande, pregúntate: ¿quién la provocó? ¿Hubo volumen detrás? ¿Es sostenible? Las respuestas están en los datos, no en la emoción del momento. 🧘",
"📉 El precio puede estar subiendo, pero si el delta es negativo, cuidado: puede haber distribución encubierta. Lee más allá de lo obvio. Lo técnico debe alinearse con lo lógico. 🧲",
"📈 Cada nivel tiene una historia. Si ves rechazo, volumen y desequilibrio, probablemente estás ante un punto de control institucional. No dejes pasar esas oportunidades. 📍"
]

async def send_daily_report(bot):
    logging.info("➡️ send_daily_report")
    for asset, (ex_id, symbol) in ASSETS.items():
        data = fetch_ohlcv(ex_id, symbol)
        if not data:
            continue
        buf = plot_chart(data, asset)
        if not buf:
            continue
        df = pd.DataFrame(data, columns=["ts","open","high","low","close","vol"])
        last = df["close"].iloc[-1]
        trend = "Alcista" if df["close"].iloc[-1] > df["close"].iloc[-5] else "Bajista"
        insight = random.choice(DAILY_INSIGHTS)
        msg = (
            f"🟠 {asset}\n"
            f"📉 Tendencia de corto plazo: {trend}.\n"
            f"🚨 Último cierre en {last:.2f}.\n"
            f"🕵️‍♂️ *{insight}*\n"
            f"🔎 Gráfico actualizado abajo 👇"
        )
        try:
            await bot.send_photo(
                chat_id=TELEGRAM_CHAT_ID,
                photo=buf,
                caption=msg,
                parse_mode="Markdown",
                disable_notification=True
            )
        except Exception as e:
            logging.error(f"[send_daily_report] send_photo {asset}: {e}")

STUDENTS = [
    ("Ana P.", "Colombia"), ("Luis D.", "Chile"), ("María R.", "México"), ("Carlos M.", "Perú"),
    ("Lucía G.", "Argentina"), ("José T.", "Venezuela"), ("Fernanda C.", "Ecuador"), ("Miguel H.", "Uruguay"),
    ("Sofía V.", "Bolivia"), ("Javier L.", "Costa Rica"), ("Valeria S.", "Panamá"), ("Pablo F.", "Paraguay"),
    ("Camila N.", "República Dominicana"), ("Andrés Q.", "Guatemala"), ("Mariana Z.", "Honduras"),
    ("Diego J.", "El Salvador"), ("Natalia B.", "Nicaragua"), ("Ricardo U.", "Cuba"), ("Laura O.", "Puerto Rico"),
    ("Andrés V.", "Colombia"), ("Marta K.", "Chile"), ("Héctor E.", "México"), ("Claudia Y.", "Perú"),
    ("Oscar P.", "Argentina"), ("Patricia W.", "Venezuela"), ("Raúl X.", "Ecuador"), ("Verónica M.", "Uruguay"),
    ("Esteban R.", "Bolivia"), ("Natalia C.", "Brasil"), ("Diego L.", "Brasil"), ("Camila T.", "México"),
    ("Andrés S.", "Perú"), ("Laura G.", "Chile"), ("Ricardo F.", "Argentina"), ("Ana M.", "Colombia"),
    ("Luis P.", "Ecuador"), ("Marta H.", "Venezuela"), ("Javier C.", "Paraguay"), ("Sofía Z.", "Uruguay")
]
MOTIVATIONAL_TITLES = [
"👑 La verdadera grandeza en el trading no se mide por una racha ganadora, sino por la disciplina de levantarse tras cada pérdida y seguir ejecutando el plan con precisión quirúrgica. ¡Sigue forjando tu leyenda todos los días! 🔥",
"🏆 Cada operación que haces con convicción y gestión adecuada te aleja del azar y te acerca al profesionalismo. No se trata de adivinar, sino de ejecutar con mentalidad de élite. ¡Tú estás construyendo resultados reales! 💼",
"🔥 El éxito en el trading no llega por impulso, llega por consistencia, revisión, enfoque y control emocional. No subestimes el poder de seguir tu sistema aun cuando el mercado te pone a prueba. ¡Ese es tu verdadero edge! ⚔️",
"💪 Ser trader no es sobre ganar rápido, es sobre ganar siempre con criterio. Cada día frente a la pantalla es una batalla mental. La victoria se logra al dominarte a ti mismo, no al mercado. ¡Disciplina es libertad! 🧠",
"🚀 No estás aquí por suerte, estás porque tomaste una decisión: mejorar, crecer y operar como los grandes. Cada jornada de trading es una oportunidad de reafirmar tu visión. ¡Haz que cada clic te acerque a tu mejor versión! 📈",
"🧠 La diferencia entre un trader amateur y uno profesional no está en las herramientas, sino en la mentalidad. Mientras unos buscan adrenalina, tú buscas consistencia. ¡Ese enfoque es el que construye libertad! 🧭",
"🎯 Cada stop que respetas, cada riesgo que gestionas, es una señal de que te estás tomando esto en serio. No subestimes el valor de operar como un profesional incluso en los días difíciles. ¡Eso es lo que te eleva! 🧘",
"📊 La paciencia no es pasividad, es estrategia en su forma más pura. Esperar el trade correcto, ejecutar con calma y salir con convicción. Ahí es donde se construyen las cuentas sólidas. ¡Hazlo simple, hazlo efectivo! 🔍",
"⚔️ En el trading, el mayor enemigo no es el mercado: eres tú mismo sin control. Domina tus emociones, respeta tu sistema y opera con intención. Solo los que dominan su mente logran consistencia real. 🛡️",
"🔑 El trader exitoso no busca tener razón todo el tiempo, busca tener razón cuando más importa. Las estadísticas están de tu lado si respetas tu edge. ¡No abandones tu ventaja por una emoción temporal! 📉",
"💼 No se trata de cantidad, se trata de calidad. Un trade bien ejecutado con disciplina vale más que cien con emoción. Recuerda: el dinero sigue a la estrategia, no a la ansiedad. 🧠",
"📈 Cada día que operas bajo un plan, afilas tu mentalidad como un bisturí. No estás improvisando, estás ejecutando con intención. Esa es la diferencia entre el trader que sobrevive y el que prospera. 🧩",
"🚨 Operar sin gestión de riesgo es como conducir sin frenos. No importa qué tan lejos vayas si no puedes detenerte cuando debes. Protege tu capital, protege tu futuro. 🎯",
"🔍 El mercado es impredecible, pero tu proceso no lo es. La verdadera confianza viene de hacer lo correcto, no de ganar siempre. ¡Céntrate en la ejecución y los resultados vendrán como consecuencia! 🛠️",
"🎖️ Cada error trae consigo una lección valiosa. Pero solo los que revisan, aprenden y ajustan pueden evolucionar. El mercado castiga la ignorancia, pero recompensa el aprendizaje. 📚",
"🌪️ Los días difíciles no te definen, tu respuesta a ellos sí. Si puedes mantenerte enfocado cuando todo parece caótico, estás más cerca del nivel élite. ¡Haz del control emocional tu mayor herramienta! 🧘",
"🔋 Cada sesión de backtesting, cada journal revisado, cada stop bien puesto... todo eso es parte de tu crecimiento. No lo subestimes. Estás construyendo un trader fuerte desde adentro. 💎",
"📚 La teoría sin ejecución es solo entretenimiento. Lleva tu conocimiento al campo de batalla, aplícalo, ajústalo, transfórmalo en resultados. ¡La acción disciplinada es lo que cambia tu cuenta! ⚙️",
"💡 Si no sabes lo que estás buscando, cualquier movimiento del mercado te va a parecer oportunidad. El trader profesional filtra, espera, y actúa solo cuando hay ventaja. 🧠",
"🧘‍♂️ Hoy no estás operando por emoción, estás operando con lógica. Y eso ya te pone por delante del 90% del mercado. Confía en tu trabajo, confía en tu proceso. 📊",
"🌟 Los sueños de libertad financiera no se construyen con impulsos, sino con reglas claras, control emocional y decisiones repetidas con excelencia. ¡Ese camino te pertenece! 💼",
"💬 Cuando la emoción sube, la lógica baja. Antes de entrar a un trade, respira, evalúa y recuerda: tú tienes un sistema, no una corazonada. ¡Esa es tu diferencia! 🧠",
"📉 Perder no te hace un mal trader. No aprender, sí. Cada pérdida es una inversión en tu evolución si sabes cómo procesarla. ¡Transforma cada caída en impulso! 🧭",
"🚀 Hay dos caminos: reaccionar al mercado o prepararte para él. Solo uno de ellos genera consistencia. ¿Cuál estás eligiendo hoy? 🧠",
"📌 El dinero no es el objetivo, es el resultado. El objetivo es la ejecución perfecta. Si logras eso, el capital viene solo. Cambia el enfoque y cambia tu destino. 🎯",
"📊 Las estadísticas son tus aliadas. No operes por lo que 'parece'. Opera por lo que sabes que funciona. Cada entrada debe tener lógica, no emoción. 💡",
"🛠️ Un buen trader no busca adrenalina, busca probabilidades. Si operas por emoción, estás apostando. Si operas por datos, estás invirtiendo. 🎰",
"⚡ La constancia no es emocionante, pero es rentable. Ser aburridamente disciplinado es lo que te convierte en parte del 1% que gana consistentemente. 💼",
"📈 A veces no operar es una decisión rentable. Saber cuándo no hacer nada también es una habilidad. La paciencia paga más que la prisa. ⏳",
"🧱 Cada día que sigues tu plan, fortaleces los cimientos de tu independencia financiera. No es rápido, pero es real. 🔐",
"🧭 No persigas al mercado, construye un plan y haz que el mercado venga a ti. Así es como operan los que viven del trading. 🧠",
"🧠 El dinero sigue a la mente enfocada. Si tu atención está en el proceso y no en la ganancia inmediata, estás en el camino correcto. 🎯",
"📚 La repetición con intención crea maestría. Si hoy repites lo correcto, mañana operarás con confianza. 🧠",
"⚔️ El mercado castiga a los impulsivos y recompensa a los pacientes. ¿Qué estás construyendo con tus decisiones hoy? ⏱️",
"📉 Cada pérdida gestionada es un recordatorio de que estás aquí para jugar el juego largo. El control hoy te permite competir mañana. 🧠",
"🧘‍♂️ Un trader profesional no necesita operar todos los días, necesita operar solo cuando el mercado ofrece ventaja. Menos es más. 🎯",
"🔍 Si no estás evaluando tus operaciones, no estás operando: estás jugando. El journal es tu espejo. 📝",
"🚀 El trading no es libertad de tiempo, es libertad mental. Y eso se consigue con estructura, no con desorden. 🔒",
"📊 La claridad vence al caos. Cuanto más claro es tu sistema, menos espacio hay para dudas. Certeza interna, resultados externos. 🎯",
"🔋 Energía, foco, repetición: así se forma el hábito ganador. Cada sesión es un entrenamiento para tu mente. 💪",
"📈 No estás solo operando gráficos, estás operando contra tu ego, tu miedo y tu impaciencia. Domina eso y dominarás el mercado. ⚔️",
"💬 Si tu operativa no tiene lógica, no tiene futuro. Cada entrada debe tener un 'por qué', no solo un 'me parece'. 📚",
"🧠 Aprende a perder bien y ganar mejor. La verdadera consistencia está en cómo gestionas ambos extremos. ⚖️",
"📌 No necesitas más indicadores, necesitas más claridad. El problema no está en la herramienta, está en cómo la usas. 🔧",
"🧭 El mercado premia la repetición de decisiones correctas, no los golpes de suerte. Tu sistema es tu mapa. 🗺️",
"📈 No hay secreto mágico, hay trabajo invisible. El verdadero éxito se construye cuando nadie está mirando. 💼",
"🧘‍♂️ Cada sesión es una oportunidad para pulir tu mentalidad, no solo tu estrategia. Crece por dentro para reflejarlo por fuera. 🌱",
"🧠 La disciplina es la habilidad de hacer lo correcto incluso cuando no tienes ganas. Eso es lo que separa al trader rentable del que solo espera suerte. 💣"
]
MOTIVATIONAL_QUOTES = [
"📈 La discipline no es una opción, es la base que sostiene todo en el trading. Sin ella, las estrategias se derrumban. Es el puente que conecta tu visión con resultados tangibles. Si eres constante, el mercado acabará reconociendo tu control. 🧠",
"📈 La paciencia y la constancia no solo son virtudes, son tu ventaja real en un entorno donde todos buscan inmediatez. El que sabe esperar el momento ideal y ejecuta con frialdad, tiene el verdadero edge sobre el resto. 🧘‍♂️",
"📈 En trading, la calma es tu mayor aliado. No se trata de reaccionar al mercado, sino de responder con criterio. La mente serena ve oportunidades donde otros solo ven caos. Mantente enfocado y el control será tuyo. 🔍",
"📈 Cada error bien analizado es una inversión en tu evolución como trader. Si aprendes de cada fallo y ajustas con humildad, cada acierto futuro será más sólido. El éxito no se construye en línea recta, sino con conciencia. 📚",
"📈 El verdadero riesgo no está en el mercado, está en ignorar tu propio plan. Saltarte tus reglas es lo más costoso que puedes hacer. La coherencia con tu sistema vale más que cualquier trade aislado. 🎯",
"📈 La gestión del riesgo no es solo una técnica, es un acto de respeto por tu capital y por ti mismo. No estás aquí para apostar, estás aquí para crecer con inteligencia. Sobrevive hoy para prosperar mañana. 🛡️",
"📈 No se trata de cuántas veces ganas, sino de cómo proteges tu cuenta cuando pierdes. Evitar grandes caídas es lo que permite que las ganancias trabajen a tu favor a largo plazo. La defensa es tan importante como el ataque. 🧠",
"📈 Un trader disciplinado no negocia con su estrategia cuando el mercado lo presiona. Opera como entrenó, incluso en los días difíciles. La diferencia entre amateur y profesional está en cómo actúa bajo presión. ⚔️",
"📈 La calma y la observación no son debilidades, son herramientas de los traders exitosos. Quien se apresura, paga caro. Quien espera y analiza, capitaliza. Menos ruido, más claridad, mejores decisiones. 🧘",
"📈 No todos los días son para ganar dinero, pero sí para ganar experiencia. Incluso en la quietud, se entrena la paciencia. Cada jornada es una inversión en tu evolución si sabes cómo observarte. 🌱",
"📈 El mercado premia la claridad y castiga la improvisación. Cada decisión tomada desde un plan sólido te acerca a tu independencia financiera. La intuición vale, pero solo cuando está basada en experiencia real. 🎯",
"📈 El camino del trader exitoso está lleno de errores transformados en aprendizaje. Nadie llega a la cima sin pasar por caídas. Lo importante es no repetirlas y ajustar con inteligencia. Tu evolución depende de tu humildad. 📉",
"📈 En un mundo que grita velocidad, tú eliges precisión. No se trata de operar mucho, sino de operar bien. Cada trade debe tener lógica, estructura y respaldo. Operar menos, pero con intención, es tu mejor estrategia. 🧠",
"📈 La constancia construye lo que el entusiasmo empieza. Ser constante con tus reglas, tu journal y tu formación es lo que te hará destacar en un mercado donde la mayoría solo busca emociones rápidas. 📊",
"📈 Aprender a perder bien es parte del juego. No huyas del error: analízalo, entiéndelo, y conviértelo en herramienta. Así es como se forjan los traders que duran años, no días, en este negocio. 🔍",
"📈 La verdadera libertad del trader llega cuando el resultado deja de influir en la emoción. Ejecutar tu plan con indiferencia al resultado es señal de madurez profesional. Operar sin apego te libera. 🧘‍♂️",
"📈 Los mercados son impredecibles, pero tu respuesta no tiene que serlo. Entrena tu mente para seguir el plan, incluso cuando la emoción quiera intervenir. El control mental es tu mayor ventaja. 🧠",
"📈 Todo lo que no gestionas, te controla. Ya sea el riesgo, la emoción o el impulso. Mientras más control interno tengas, más fácil es manejar el caos externo. Y eso es lo que convierte al trader en estratega. 💼",
"📈 Cada día frente al gráfico es una oportunidad para ser más preciso, más disciplinado y más consciente. No desperdicies sesiones esperando suerte. Usa cada minuto como si fuera un entrenamiento de élite. 🥇",
"📈 El dinero es una consecuencia, no un objetivo. El verdadero objetivo es la ejecución perfecta, el respeto a tus reglas y la consistencia emocional. Si enfocas allí, los resultados seguirán inevitablemente. 🎯",
"📈 La diferencia entre un trader rentable y uno estancado suele estar en lo que hacen fuera del horario de mercado. Estudiar, revisar, afilar la mente… todo eso también es trading. ⚙️",
"📈 Si buscas emoción, estás en el lugar equivocado. El trading profesional es metódico, repetitivo y disciplinado. Lo aburrido es rentable cuando sabes lo que estás haciendo. 🔁",
"📈 Una buena entrada no siempre será ganadora, pero una mala entrada puede arruinar tu sesión. Aprende a elegir con paciencia y no entres por aburrimiento. Cada click debe tener propósito. 🖱️",
"📈 Tu plan de trading es tu escudo. No lo traiciones en los momentos difíciles, porque ahí es donde se forja el carácter. Mantente firme a lo que diseñaste en frío, no lo cambies en caliente. 🔥",
"📈 La clave no es evitar las pérdidas, es saber manejarlas. Cada stop bien colocado es una victoria mental, no una derrota. Operar con claridad es más rentable que operar con esperanza. 🛑",
"📈 La mentalidad ganadora no se mide en días verdes, sino en cómo te comportas en los rojos. Mantén la cabeza fría, aprende de cada caída y vuelve al mercado con más enfoque. 💎",
"📈 El mejor setup no sirve de nada si lo operas con miedo o avaricia. La gestión emocional es el 80% del rendimiento de un trader. Trabaja tu mente tanto como trabajas tus análisis. 🧘",
"📈 Operar es sencillo. Difícil es mantener la coherencia, no caer en la trampa del mercado y ejecutar el mismo proceso todos los días. Ahí está la verdadera habilidad. 💡",
"📈 Los traders mediocres buscan razones para entrar. Los traders profesionales buscan razones para no entrar. Solo se arriesgan cuando hay ventaja clara. Esa es la diferencia. 🔍",
"📈 La confianza real no viene de ganar una operación, sino de ejecutar correctamente una y otra vez. Es el resultado de miles de decisiones disciplinadas, no de suerte. 🧠",
"📈 El mercado es un espejo: refleja tu nivel de preparación, tu paciencia y tu control emocional. Si no estás obteniendo los resultados que deseas, mira hacia adentro. 🪞",
"📈 Cada sesión es una oportunidad para ajustar tu proceso. La perfección no existe, pero el refinamiento constante te acerca cada vez más a la excelencia. 🎯",
"📈 Tu futuro financiero no depende de un trade, sino de tu consistencia. Piensa en grande, actúa con precisión y no sacrifiques lo estratégico por lo inmediato. 🧱",
"📈 Cada regla que respetas fortalece tu confianza. Cada atajo que tomas debilita tu estructura mental. Construye con base sólida y tus resultados serán inevitables. 🧠",
"📈 Deja que otros persigan ganancias rápidas. Tú estás construyendo una habilidad para toda la vida. Trading no es un sprint, es una maratón mental de alto rendimiento. 🏁",
"📈 Aceptar que no controlarás el mercado es liberador. Lo que sí puedes controlar es cómo piensas, decides y ejecutas. Ahí está tu verdadero poder. 💥",
"📈 Un sistema rentable no sirve si tú no lo ejecutas con consistencia. La herramienta no hace al trader, la mente detrás de la herramienta sí. 🧰",
"📈 Si no puedes controlar un stop, no podrás controlar una ganancia grande. Todo empieza por lo básico. Domina lo pequeño y lo grande vendrá solo. 📉",
"📈 Cada operación es una declaración de quién eres como trader. Haz que cada decisión cuente. Opera con identidad, no con inseguridad. ⚔️",
"📈 No necesitas más indicadores, necesitas más claridad. Tu mayor edge no está en el gráfico, está en tu cabeza. 🔍",
"📈 Cada vez que te apegas al resultado, pierdes control del proceso. Céntrate en lo que puedes manejar y los resultados llegarán como consecuencia natural. 🔁",
"📈 El éxito en el trading no se improvisa. Se construye con hábitos, se fortalece con repetición y se mantiene con control. Esa es tu misión diaria. 🧩",
"📈 Si no estás dispuesto a pasar por incomodidad, no estás listo para ganar. El crecimiento siempre duele antes de multiplicarse. Acéptalo. 🔥",
"📈 Cada backtest, cada journaling, cada revisión mental es una inversión que no se ve... hasta que un día marca toda la diferencia. 💼",
"📈 Las emociones no son el problema. El problema es no tener un plan para actuar a pesar de ellas. El trader exitoso opera con estructura, no con estado de ánimo. 🧘‍♂️",
"📈 El mercado no cambia por ti. Eres tú quien debe cambiar por dentro para poder fluir con él. Si te adaptas, prosperas. Si reaccionas, pierdes. 🔄",
"📈 Un plan sin ejecución es solo una idea. Una estrategia sin gestión es solo una ilusión. La magia ocurre cuando piensas, actúas y repites con precisión. ✨",
"📈 No estás aquí por casualidad. Estás aquí porque estás dispuesto a entender, fallar, mejorar y repetir. Eso es ser trader. 🎓"
]

async def send_daily_ranking(bot):
    logging.info("➡️ send_daily_ranking")
    top3 = random.sample(STUDENTS, 3)
    medals = ["🥇","🥈","🥉"]
    lines = ["📊 *RANKING DIARIO – ALUMNOS SEÑAL X*\n"]
    for i,(name, country) in enumerate(top3):
        wins = random.randint(5,8)
        losses = random.choice([0,1])
        total = wins + losses
        trade_text = f"{wins} ganadas / {losses} perdidas" if losses else f"{wins} victorias seguidas"
        profit = random.randint(300,600)
        accuracy = wins/total*100
        lines.append(f"{medals[i]} {name} ({country}) – ✅ {trade_text} — 💰 ${profit} de ganancia – {accuracy:.0f}% de acierto")
    extra = random.randint(25,35)
    title = random.choice(MOTIVATIONAL_TITLES)
    quote = random.choice(MOTIVATIONAL_QUOTES)
    msg = "\n\n".join(lines) + f"\n\n🔥 Más de {extra} estudiantes ganaron más de $150 hoy!\n{title}\n{quote}"
    try:
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=msg,
            parse_mode="Markdown"
        )
    except Exception as e:
        logging.error(f"[send_daily_ranking] send_message: {e}")

OBSERVATIONS_BTC = [
"📈 BTC muestra fuerza al mantenerse por encima de la LTA de 4h, pero la clave estará en ver si el volumen confirma intención. Si hay rechazo en zonas de oferta, podríamos ver una consolidación antes de otro intento alcista. Paciencia y lectura del contexto. 🔍",
"⚠️ La estructura actual de BTC sigue siendo alcista en el marco diario, pero hay presencia institucional cerca de los $60K. Si no logra superarlo con convicción, podríamos ver un retroceso controlado hacia zonas de liquidez inferior. 🎯",
"🔄 BTC está atrapado en un rango de alta compresión. Los grandes jugadores están absorbiendo liquidez antes del movimiento real. Evita entradas impulsivas. Espera ruptura validada por volumen para actuar con confianza. 📊",
"🚨 BTC podría estar construyendo un patrón de distribución en temporalidades mayores. El rechazo constante en máximos y falta de continuación podrían indicar agotamiento. Observa la reacción del precio ante zonas clave. ⚖️",
"🧠 El comportamiento reciente del BTC indica manipulación de stops en ambos extremos. Esto es típico cuando el mercado está en manos institucionales. No operes el ruido, enfócate en la estructura general. 🧭",
"📊 BTC muestra divergencias entre el precio y el volumen en marcos de 1h y 4h. Aunque el precio sube, el volumen no acompaña. Esto suele ser señal de debilidad. Precaución si estás buscando largos. 🛑",
"🔍 BTC mantiene estructura de máximos y mínimos ascendentes, pero la falta de momentum en rompimientos indica posible necesidad de reacumulación. Si respeta la zona de $56K, el sesgo sigue siendo positivo. 📈",
"🧘 BTC viene de una secuencia de movimientos laterales tras impulsos alcistas. Este comportamiento sugiere que el mercado está esperando datos macro o decisión institucional para definir nueva dirección. ⏳",
"📉 Si BTC pierde la LTA de 4h con volumen agresivo, se abriría espacio para una corrección hacia $52K–$50K, donde hay liquidez pendiente. No es momento de adivinar: el mercado debe confirmarlo. ⚠️",
"📈 Mientras BTC mantenga soporte sobre los $58K y respete la estructura ascendente, el escenario sigue siendo de continuación. La clave es esperar confluencias técnicas antes de tomar posición. 🔎"
]

OBSERVATIONS_OTHERS = [
"📉 Altcoins mostrando debilidad relativa frente a BTC. Dominancia está al alza, lo que indica preferencia por activos mayores. Mantente atento: muchas alts podrían buscar soporte más profundo antes de rebotar. ⚖️",
"📊 ETH se encuentra lateralizando sobre soporte semanal importante. Si pierde esa zona, podríamos ver caída rápida hacia los $2.700. Por ahora, el volumen no acompaña un breakout. Se impone la cautela. 🔍",
"🔁 Muchas altcoins están en fase de reacumulación tras correcciones agresivas. Esto suele ser preludio de movimientos fuertes. Pero sin volumen, no hay entrada. Espera confirmaciones. 🧠",
"🚨 OTC se mantiene sin dirección clara. El comportamiento lateral sugiere que los grandes aún no toman decisión. Ideal para scalping o setups de rebote técnico. Nada de operar sin contexto. ⚠️",
"📈 Algunas midcaps están mostrando divergencias alcistas en temporalidades bajas. Este tipo de señales puede anticipar recuperación, pero solo si el BTC no genera presión bajista. Confluencia es clave. 🧲",
"🧘 El mercado de altcoins está en fase de espera institucional. No confundas lateralización con debilidad. A veces, los movimientos más violentos nacen del silencio. Observa sin forzar entradas. 🧘‍♂️",
"🧠 Dominancia de BTC sigue condicionando las alts. Si continúa subiendo, difícilmente veremos recuperación significativa fuera de BTC y ETH. Mantente en pares fuertes o fuera del mercado por ahora. 🎯",
"📉 Algunas altcoins rompieron soportes clave sin volumen. Esto suele indicar trampa bajista o falta de interés institucional. No operes en zonas muertas. Solo entra donde hay validación. 🚫",
"📊 Tokens de IA y DeFi están teniendo un repunte técnico, pero aún sin estructura sólida. Podría ser solo un alivio. Acompaña con gestión de riesgo extrema si decides entrar. 🛡️",
"📈 Si BTC se estabiliza, algunas altcoins podrían formar estructuras de reversión. Oportunidades están surgiendo, pero requieren paciencia. No te adelantes a un mercado que aún no muestra intención real. 🔍"
]

TIPS = [
"🧠 Evita operar los primeros 15 minutos de sesión: es donde más se caza liquidez y menos sentido tiene el movimiento. Espera estructura, volumen y confirmación para proteger tu capital. No entres en la trampa del impulso. 🔒",
"📊 Tener plan de trading no es opcional, es supervivencia. Sin plan, cada entrada se vuelve una apuesta emocional. Define tus setups, condiciones y puntos de salida. ¡El mercado no perdona improvisación! ⚠️",
"🧘 El mejor trader no es el más activo, es el más selectivo. Operar menos, pero con calidad, supera cualquier estrategia de alta frecuencia sin gestión emocional. Calidad sobre cantidad, siempre. 🎯",
"📈 Antes de buscar ganancia, busca protección. La gestión del riesgo es lo que separa a los que sobreviven de los que se queman. Cada entrada debe tener su salida definida antes del clic. 🛡️",
"🧠 Si estás dudando, es porque no hay claridad. Y si no hay claridad, no operes. Las mejores operaciones no te hacen dudar, te invitan a actuar con convicción. Aprende a respetar tus dudas. ⚖️",
"📉 Cuando estás en una racha negativa, tu única misión es proteger capital y recuperar objetividad. Operar para 'recuperar lo perdido' es una de las formas más rápidas de autodestrucción. ❌",
"📊 Anota todo. No confíes en tu memoria. Un trader profesional aprende más de sus propios errores que de cualquier curso. Tu journal es tu mejor mentor. 📝",
"📈 Menos es más. Un solo setup bien trabajado puede ser más rentable que 10 indicadores. Simplifica tu operativa y enfócate en lo que realmente puedes dominar. 🧩",
"🧭 Nunca operes sin contexto. Una vela no cuenta toda la historia. Antes de abrir cualquier operación, analiza estructura, volumen, liquidez y entorno macro. Eso es operar con ventaja. 🔍",
"💡 Si tienes que convencerte de que una entrada es buena, probablemente no lo es. Las mejores setups gritan claridad. Aprende a esperar por ellas, no a forzar el mercado. 🧘‍♂️"
]

EDUCATIONAL_ALERTS = [
    "⚠️ La mayoría de los traders pierde intentando recuperar rápido. Evita el ciclo emocional.",
    "⚠️ No operes sin un plan claro. La improvisación es el camino al fracaso.",
    "⚠️ Gestiona tu riesgo siempre. Una mala operación puede acabar con tu capital.",
    "⚠️ La paciencia es clave en trading. Espera setups de alta probabilidad.",
    "⚠️ Aprende de tus errores. Revisar trades perdidos acelera tu crecimiento.",
    "⚠️ Evita el overtrading. Menos operaciones, mejores resultados.",
    "⚠️ Mantén un journal de trading. Es tu mejor herramienta para mejorar.",
    "⚠️ No sigas ciegamente señales. Entiende el porqué detrás de cada trade.",
    "⚠️ Controla tus emociones. El miedo y la avaricia son tus peores enemigos.",
    "⚠️ Diversifica, pero no exageres. Enfócate en lo que conoces bien.",
    "⚠️ Usa stops siempre. Protege tu capital ante lo inesperado.",
    "⚠️ Estudia el mercado diariamente. El conocimiento es tu edge real.",
    "⚠️ No inviertas dinero que no puedas perder. Trading no es gambling.",
    "⚠️ Toma breaks. Una mente fresca toma mejores decisiones.",
    "⚠️ Sigue tendencias, no luches contra el mercado.",
    "⚠️ Verifica noticias. Rumores pueden ser trampas institucionales.",
    "⚠️ Aprende análisis técnico y fundamental. Ambas son esenciales.",
    "⚠️ Sé consistente con tu estrategia. Cambiarla constantemente falla.",
    "⚠️ Celebra pequeñas victorias. El trading es un maratón, no sprint.",
    "⚠️ Busca mentoría. Acelera tu curva de aprendizaje con experiencia ajena."
]

async def send_educational_alert(bot):
    logging.info("➡️ send_educational_alert")
    alert = random.choice(EDUCATIONAL_ALERTS)
    try:
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=alert,
            parse_mode="Markdown"
        )
    except Exception as e:
        logging.error(f"[send_educational_alert] send_message: {e}")

# ——————————————————————————————
# 2. BOT DE SINAIS (Sync) – Envia sinal + explicação + resultado automático
# ——————————————————————————————
def fetch_twelvedata_time_series(pair: str, interval: str = None, outputsize: int = None):
    symbol = TWELVE_DATA_SYMBOLS.get(pair)
    if not symbol or not TWELVE_DATA_API_KEY:
        return None

    url = f"{TWELVE_DATA_API_BASE_URL}/time_series"
    params = {
        "symbol": symbol,
        "interval": interval or SIGNAL_CHART_INTERVAL,
        "outputsize": outputsize or SIGNAL_CHART_OUTPUTSIZE,
        "timezone": "America/Sao_Paulo",
        "apikey": TWELVE_DATA_API_KEY,
    }

    try:
        resp = requests.get(url, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and data.get('status') == 'error':
            raise RuntimeError(data.get('message', 'Twelve Data error'))

        values = data.get('values') or []
        if not values:
            return None

        df = pd.DataFrame(values)
        required_cols = ["datetime", "open", "high", "low", "close"]
        if any(col not in df.columns for col in required_cols):
            return None

        for col in ["open", "high", "low", "close"]:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        if 'volume' in df.columns:
            df['volume'] = pd.to_numeric(df['volume'], errors='coerce').fillna(0)
        else:
            df['volume'] = 0

        df['datetime'] = pd.to_datetime(df['datetime'], errors='coerce')
        df = df.dropna(subset=['datetime', 'open', 'high', 'low', 'close']).sort_values('datetime')
        if df.empty:
            return None
        df = df.set_index('datetime')
        return df[["open", "high", "low", "close", "volume"]]
    except Exception as e:
        logging.error(f"[fetch_twelvedata_time_series] {pair}: {e}")
        return None


def choose_signal_from_market_data(pair: str, df: pd.DataFrame) -> tuple[str, str]:
    work = df.copy()
    work['ema9'] = work['close'].ewm(span=9, adjust=False).mean()
    work['ema21'] = work['close'].ewm(span=21, adjust=False).mean()
    last = work.iloc[-1]
    prev = work.iloc[-2] if len(work) > 1 else last

    bullish = (last['ema9'] >= last['ema21']) and (last['close'] >= last['ema9'] or last['close'] >= prev['close'])
    direction = 'COMPRA' if bullish else 'VENTA'
    emoji = '🟢' if direction == 'COMPRA' else '🔴'
    return direction, emoji


def build_signal_chart(df: pd.DataFrame, pair: str, direction: str):
    try:
        work = df.copy().tail(max(40, min(len(df), SIGNAL_CHART_OUTPUTSIZE)))
        work['EMA 9'] = work['close'].ewm(span=9, adjust=False).mean()
        work['EMA 21'] = work['close'].ewm(span=21, adjust=False).mean()

        market_colors = mpf.make_marketcolors(
            up='#00c853',
            down='#ff1744',
            wick={'up': '#00e676', 'down': '#ff5252'},
            edge={'up': '#00e676', 'down': '#ff5252'},
            volume='inherit'
        )
        style = mpf.make_mpf_style(
            base_mpf_style='nightclouds',
            base_mpl_style='dark_background',
            marketcolors=market_colors,
            facecolor='#0f1116',
            figcolor='#0f1116',
            gridcolor='#2a2f38',
            y_on_right=True
        )
        addplots = [
            mpf.make_addplot(work['EMA 9'], width=1.0),
            mpf.make_addplot(work['EMA 21'], width=1.0),
        ]

        title = f"{pair} • SESGO {direction}"
        buf = io.BytesIO()
        mpf.plot(
            work[['open', 'high', 'low', 'close', 'volume']],
            type='candle',
            style=style,
            title=title,
            addplot=addplots,
            volume=False,
            tight_layout=True,
            datetime_format='%H:%M',
            xrotation=0,
            savefig=dict(fname=buf, format='png', dpi=130, bbox_inches='tight', pad_inches=0.2),
            returnfig=False,
        )
        buf.seek(0)
        plt.close('all')
        return buf
    except Exception as e:
        logging.error(f"[build_signal_chart] {pair}: {e}")
        plt.close('all')
        return None


def build_market_based_explanation(pair: str, direction: str, df: pd.DataFrame) -> str:
    work = df.copy()
    work['ema9'] = work['close'].ewm(span=9, adjust=False).mean()
    work['ema21'] = work['close'].ewm(span=21, adjust=False).mean()
    delta = work['close'].diff().fillna(0)
    gains = delta.clip(lower=0).rolling(14).mean()
    losses = (-delta.clip(upper=0)).rolling(14).mean().replace(0, 1e-9)
    rs = gains / losses
    rsi = 100 - (100 / (1 + rs))
    work['rsi14'] = rsi.fillna(method='bfill').fillna(50)

    last = work.iloc[-1]
    prev = work.iloc[-2] if len(work) > 1 else last
    recent_high = float(work['high'].tail(12).max())
    recent_low = float(work['low'].tail(12).min())
    momentum = 'comprador' if direction == 'COMPRA' else 'vendedor'
    structure = 'máximos y mínimos crecientes' if direction == 'COMPRA' else 'presión bajista con secuencia descendente'
    bias = 'alcista' if direction == 'COMPRA' else 'bajista'
    trigger = 'por encima' if direction == 'COMPRA' else 'por debajo'
    continuation = 'continuación al alza' if direction == 'COMPRA' else 'continuación a la baja'

    return (
        f"Explicación técnica para {pair}:\n"
        f"Sesgo {bias} respaldado por EMA 9 en {last['ema9']:.5f} y EMA 21 en {last['ema21']:.5f}, "
        f"con precio cerrando {trigger} de la media rápida. El RSI de 14 periodos marca {last['rsi14']:.1f}, "
        f"manteniendo un impulso {momentum}. En la estructura reciente observamos {structure}, "
        f"mientras el rango inmediato entre {recent_low:.5f} y {recent_high:.5f} deja espacio para {continuation}. "
        f"La vela más reciente cerró en {last['close']:.5f} frente a {prev['close']:.5f} de la anterior, "
        f"lo que mantiene la lectura alineada con la dirección enviada."
    )


def send_photo_message(token: str, chat_id: str, photo_bytes: bytes, caption: str | None = None, reply_to_message_id: int | None = None):
    payload = {'chat_id': chat_id}
    if caption:
        payload['caption'] = caption
        payload['parse_mode'] = 'HTML'
    if reply_to_message_id is not None:
        payload['reply_parameters'] = {'message_id': reply_to_message_id}
    return telegram_api_request(token, 'sendPhoto', payload=payload, files={'photo': ('signal_chart.png', photo_bytes, 'image/png')})


def send_broadcast_photo(photo_buffer, caption: str | None = None, reply_to_by_channel: dict | None = None):
    if photo_buffer is None:
        return []
    raw = photo_buffer.getvalue() if hasattr(photo_buffer, 'getvalue') else photo_buffer
    results = []
    for idx, (token, chat_id) in enumerate(zip(TOKENS, CHAT_IDS)):
        reply_to_message_id = None
        if reply_to_by_channel:
            reply_to_message_id = reply_to_by_channel.get(idx)
        result = send_photo_message(token, chat_id, raw, caption=caption, reply_to_message_id=reply_to_message_id)
        results.append(result)
    return results

TWELVE_DATA_SYMBOLS = {
    "EURUSD": "EUR/USD",
    "EURJPY": "EUR/JPY",
    "GBPJPY": "GBP/JPY",
    "USDJPY": "USD/JPY",
    "AUDCAD": "AUD/CAD",
    "EURCAD": "EUR/CAD",
    "AUDJPY": "AUD/JPY",
}

active_signals = {}

def telegram_api_request(token: str, method: str, payload=None, files=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        if files:
            form_payload = {}
            for key, value in (payload or {}).items():
                if isinstance(value, (dict, list)):
                    form_payload[key] = json.dumps(value, ensure_ascii=False)
                else:
                    form_payload[key] = value
            resp = requests.post(url, data=form_payload, files=files, timeout=20)
        else:
            resp = requests.post(url, json=payload or {}, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if not data.get('ok'):
            raise RuntimeError(data.get('description', 'Telegram API error'))
        return data.get('result')
    except Exception as e:
        logging.error(f"Falha em {method} para token final {token[-6:]}: {e}")
        return None

def send_html_message(token: str, chat_id: str, text: str, reply_to_message_id: int | None = None):
    payload = {
        'chat_id': chat_id,
        'text': text,
        'parse_mode': 'HTML',
        'link_preview_options': {'is_disabled': True},
    }
    if reply_to_message_id is not None:
        payload['reply_parameters'] = {'message_id': reply_to_message_id}
    return telegram_api_request(token, 'sendMessage', payload=payload)

def send_win_sticker(token: str, chat_id: str, reply_to_message_id: int | None = None):
    if not WIN_STICKER:
        return None
    payload = {'chat_id': chat_id}
    if reply_to_message_id is not None:
        payload['reply_parameters'] = {'message_id': reply_to_message_id}

    local_path = Path(WIN_STICKER)
    if local_path.exists() and local_path.is_file():
        with local_path.open('rb') as f:
            return telegram_api_request(
                token,
                'sendSticker',
                payload=payload,
                files={'sticker': f}
            )

    payload['sticker'] = WIN_STICKER
    return telegram_api_request(token, 'sendSticker', payload=payload)

def send_broadcast_html(text: str, reply_to_by_channel: dict | None = None, send_sticker_first: bool = False):
    results = []
    for idx, (token, chat_id) in enumerate(zip(TOKENS, CHAT_IDS)):
        reply_to_message_id = None
        if reply_to_by_channel:
            reply_to_message_id = reply_to_by_channel.get(idx)
        if send_sticker_first:
            send_win_sticker(token, chat_id, reply_to_message_id=reply_to_message_id)
        result = send_html_message(token, chat_id, text, reply_to_message_id=reply_to_message_id)
        results.append(result)
    return results

def build_signal_message(pair: str, direction: str, emoji: str, entry_local: str) -> str:
    return "".join([
        f"<b>{html.escape(pair)} — {html.escape(direction)} {emoji}</b>\n",
        f"⏰ Entrada: <b>{html.escape(entry_local)}</b>\n\n",
        f"• Duração: {EXPIRY}min\n",
        f"• Zona horaria: UTC-3\n",
        f"• 2 Gale opcional\n\n",
        f"🎁 <a href=\"{html.escape(SIGNAL_LINK_URL, quote=True)}\">Haz clic aquí para crear tu cuenta y recibir un bono especial para comenzar a operar</a> (Usa el código <b>{html.escape(BONUS_CODE)}</b>)\n\n",
        f"📚 <a href=\"{html.escape(MINI_COURSE_URL, quote=True)}\">¿Aún no sabes cómo operar? ¡Mira el mini curso gratuito!</a>\n\n",
        f"👑 <a href=\"{html.escape(VIP_BOT_URL, quote=True)}\">VIP SECRETO: @accesosecretvip_bot</a>",
    ])


def fetch_twelvedata_rate(pair: str):
    symbol = TWELVE_DATA_SYMBOLS.get(pair)
    if not symbol or not TWELVE_DATA_API_KEY:
        return None
    url = f"{TWELVE_DATA_API_BASE_URL}/exchange_rate"
    params = {
        "symbol": symbol,
        "apikey": TWELVE_DATA_API_KEY,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and data.get('status') == 'error':
            raise RuntimeError(data.get('message', 'Twelve Data error'))
        rate = data.get('rate')
        if rate is None:
            return None
        return float(rate)
    except Exception as e:
        logging.error(f"[fetch_twelvedata_rate] {pair}: {e}")
        return None


def build_win_text(pair: str, stage: int) -> str:
    labels = {
        0: 'WIN DIRECTO',
        1: 'WIN GALE 1',
        2: 'WIN GALE 2',
    }
    return f"<b>✅{html.escape(pair)} {labels.get(stage, 'WIN')}✅</b>"


def build_loss_text() -> str:
    return "💔 Perdimos esa, pero volveremos más fuertes en la próxima. 🙏"


def schedule_entry_capture(signal_id: str, run_at: datetime):
    signal_scheduler.add_job(
        lambda sid=signal_id: capture_entry_price(sid),
        'date',
        run_date=run_at,
        misfire_grace_time=90,
        coalesce=True,
        id=f"signal-entry-{signal_id}",
        replace_existing=True,
    )


def schedule_leg_evaluation(signal_id: str, stage: int, run_at: datetime):
    signal_scheduler.add_job(
        lambda sid=signal_id, st=stage: resolve_signal_leg(sid, st),
        'date',
        run_date=run_at,
        misfire_grace_time=90,
        coalesce=True,
        id=f"signal-result-{signal_id}-{stage}",
        replace_existing=True,
    )


def capture_entry_price(signal_id: str, fetch_retry: int = 0):
    signal = active_signals.get(signal_id)
    if not signal:
        logging.warning(f"[capture_entry_price] sinal {signal_id} não encontrado")
        return

    pair = signal['pair']
    entry_price = fetch_twelvedata_rate(pair)
    if entry_price is None:
        if fetch_retry + 1 < RESULT_FETCH_RETRIES:
            retry_at = datetime.now(tz_sp) + timedelta(seconds=RESULT_FETCH_RETRY_DELAY_SECONDS)
            signal_scheduler.add_job(
                lambda sid=signal_id, fr=fetch_retry + 1: capture_entry_price(sid, fr),
                'date',
                run_date=retry_at,
                misfire_grace_time=60,
                coalesce=True,
            )
            logging.warning(f"[capture_entry_price] sem preço para {pair}; retry {fetch_retry + 1}")
            return
        text = (
            f"⚠️ <b>RESULTADO NO DISPONIBLE</b>\n"
            f"{html.escape(pair)} — {html.escape(signal['direction'])}\n"
            f"No fue posible capturar el precio de entrada con Twelve Data."
        )
        send_broadcast_html(text, reply_to_by_channel=signal['reply_map'])
        active_signals.pop(signal_id, None)
        return

    signal['leg_entry_prices'][0] = entry_price
    first_result_at = signal['entry_dt'] + timedelta(minutes=EXPIRY, seconds=RESULT_PRICE_DELAY_SECONDS)
    schedule_leg_evaluation(signal_id, 0, first_result_at)
    logging.info(f"[capture_entry_price] {pair} entrada capturada em {entry_price}")


def resolve_signal_leg(signal_id: str, stage: int, fetch_retry: int = 0):
    signal = active_signals.get(signal_id)
    if not signal:
        logging.warning(f"[resolve_signal_leg] sinal {signal_id} não encontrado")
        return

    pair = signal['pair']
    direction = signal['direction']
    entry_price = signal['leg_entry_prices'].get(stage)
    close_price = fetch_twelvedata_rate(pair)

    if entry_price is None or close_price is None:
        if fetch_retry + 1 < RESULT_FETCH_RETRIES:
            retry_at = datetime.now(tz_sp) + timedelta(seconds=RESULT_FETCH_RETRY_DELAY_SECONDS)
            signal_scheduler.add_job(
                lambda sid=signal_id, st=stage, fr=fetch_retry + 1: resolve_signal_leg(sid, st, fr),
                'date',
                run_date=retry_at,
                misfire_grace_time=60,
                coalesce=True,
            )
            logging.warning(f"[resolve_signal_leg] sem preço para {pair} estágio {stage}; retry {fetch_retry + 1}")
            return

        text = (
            f"⚠️ <b>RESULTADO NO DISPONIBLE</b>\n"
            f"{html.escape(pair)} — {html.escape(direction)}\n"
            f"No fue posible confirmar el resultado con Twelve Data."
        )
        send_broadcast_html(text, reply_to_by_channel=signal['reply_map'])
        active_signals.pop(signal_id, None)
        return

    if direction == 'COMPRA':
        is_win = close_price > entry_price
    else:
        is_win = close_price < entry_price

    if is_win:
        text = build_win_text(pair, stage)
        send_broadcast_html(text, reply_to_by_channel=signal['reply_map'], send_sticker_first=True)
        active_signals.pop(signal_id, None)
        return

    if stage < 2:
        next_stage = stage + 1
        signal['leg_entry_prices'][next_stage] = close_price
        next_leg_end = signal['entry_dt'] + timedelta(minutes=EXPIRY * (next_stage + 1), seconds=RESULT_PRICE_DELAY_SECONDS)
        schedule_leg_evaluation(signal_id, next_stage, next_leg_end)
        logging.info(
            f"[resolve_signal_leg] {pair} {direction} não ganhou no estágio {stage}; aguardando estágio {next_stage}"
        )
        return

    send_broadcast_html(build_loss_text(), reply_to_by_channel=signal['reply_map'])
    active_signals.pop(signal_id, None)


def generate_explanation(pair: str, dir_text: str) -> str:
    tendencia = 'alcista' if dir_text == 'COMPRA' else 'bajista'
    direction_span = 'compra' if dir_text == 'COMPRA' else 'venta'
    templates = [
        f"Explicación técnica para {pair}: Sesgo {tendencia} validado por confluencia entre medias móviles, estructura reciente y presión de {direction_span} en la zona operativa.",
        f"Explicación técnica para {pair}: La lectura del precio mantiene coherencia con una idea {tendencia}, apoyada por continuidad de momentum y defensa técnica del lado de {direction_span}.",
        f"Explicación técnica para {pair}: El contexto intradía favorece {direction_span}, con estructura {tendencia} y mejor probabilidad mientras el precio respete la zona actual.",
    ]
    return random.choice(templates)

def get_next_signal_time(now_local: datetime) -> datetime:
    today = now_local.date()
    base_today = datetime.combine(today, datetime.min.time())

    for hour, minute in SIGNAL_SLOTS:
        slot_time = tz_sp.localize(base_today.replace(hour=hour, minute=minute))
        if slot_time > now_local:
            return slot_time

    tomorrow = today + timedelta(days=1)
    first_hour, first_minute = SIGNAL_SLOTS[0]
    base_tomorrow = datetime.combine(tomorrow, datetime.min.time())
    return tz_sp.localize(base_tomorrow.replace(hour=first_hour, minute=first_minute))


def gen_signal():
    now_local = datetime.now(tz_sp)
    pairs = ['EURUSD','EURJPY','GBPJPY','USDJPY','AUDCAD','EURCAD','AUDJPY']
    chart_df = None
    pair = None

    shuffled_pairs = pairs[:]
    random.shuffle(shuffled_pairs)
    for candidate in shuffled_pairs:
        df = fetch_twelvedata_time_series(candidate)
        if df is not None and len(df) >= 25:
            pair = candidate
            chart_df = df
            break

    if pair is None:
        pair = random.choice(pairs)
        direction = random.choice(['COMPRA','VENTA'])
        emoji = '🟢' if direction == 'COMPRA' else '🔴'
    else:
        direction, emoji = choose_signal_from_market_data(pair, chart_df)

    entry_dt = now_local + timedelta(minutes=10)
    entry_local = entry_dt.strftime('%H:%M')

    msg = build_signal_message(pair, direction, emoji, entry_local)
    sent_messages = send_broadcast_html(msg)
    reply_map = {}
    for idx, result in enumerate(sent_messages):
        if result and 'message_id' in result:
            reply_map[idx] = result['message_id']
    logging.info(f"Signal sent: {pair} {direction} at {now_local.strftime('%H:%M')}")

    if chart_df is not None:
        chart_buffer = build_signal_chart(chart_df, pair, direction)
        if chart_buffer is not None:
            send_broadcast_photo(chart_buffer, caption=f"📊 <b>{pair}</b> • Confirmación visual del setup {direction.lower()}", reply_to_by_channel=reply_map)

    if chart_df is not None:
        explanation = build_market_based_explanation(pair, direction, chart_df)
    else:
        explanation = generate_explanation(pair, direction)

    signal_scheduler.add_job(
        lambda text=explanation, replies=reply_map: send_broadcast_html(text, reply_to_by_channel=replies),
        'date',
        run_date=now_local + timedelta(minutes=3),
        misfire_grace_time=30,
        coalesce=True
    )

    signal_id = uuid.uuid4().hex
    active_signals[signal_id] = {
        'pair': pair,
        'direction': direction,
        'entry_dt': entry_dt,
        'reply_map': reply_map,
        'leg_entry_prices': {},
    }
    if RESULT_PROVIDER == "twelvedata" and TWELVE_DATA_API_KEY:
        schedule_entry_capture(signal_id, entry_dt)
    else:
        logging.info("Resultado automático desativado ou sem Twelve Data configurado.")

    next_time = get_next_signal_time(now_local + timedelta(minutes=1))
    signal_scheduler.add_job(
        gen_signal,
        'date',
        run_date=next_time,
        misfire_grace_time=30,
        coalesce=True
    )

# Scheduler de sinais
signal_scheduler = BlockingScheduler(timezone=tz_sp)

def start_signal_scheduler():
    keep_alive()
    first = get_next_signal_time(datetime.now(tz_sp))
    signal_scheduler.add_job(
        gen_signal,
        'date',
        run_date=first,
        misfire_grace_time=30,
        coalesce=True
    )
    logging.info(f"Bot de sinais iniciado; primeiro sinal em {first.strftime('%Y-%m-%d %H:%M')}")
    signal_scheduler.start()

# ——————————————————————————————
# Bot de conteúdo (Async) – Cron Jobs
# ——————————————————————————————
async def main():
    bot = TelegramBot(token=TELEGRAM_TOKEN)
    sched = AsyncIOScheduler(timezone=tz_sp)
    sched.add_job(send_daily_report,        "cron", hour=7,  minute=10, args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_daily_report,        "cron", hour=14, minute=0, args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_daily_report,        "cron", hour=20, minute=0, args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_educational_alert,   "cron", hour=8,  minute=5,  args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_educational_alert,   "cron", hour=13, minute=30, args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_educational_alert,   "cron", hour=17, minute=30, args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_daily_ranking,       "cron", hour=20, minute=0,  args=(bot,), misfire_grace_time=60, coalesce=True)
    sched.add_job(send_educational_alert,   "cron", hour=21, minute=10, args=(bot,), misfire_grace_time=60, coalesce=True)
    logging.info("Scheduler de conteúdo iniciado (estratégico ao longo do dia, UTC-3)...")
    sched.start()
    while True:
        await asyncio.sleep(60)

if __name__ == "__main__":
    Thread(target=start_signal_scheduler, daemon=True).start()
    asyncio.run(main())
