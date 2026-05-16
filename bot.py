"""
╔══════════════════════════════════════════════════════════════════╗
║       🤖 Asistente Inteligente de Búsqueda de Empleo 🤖        ║
║     Discord Bot + Groq AI + LinkedIn/Remotive/RemoteOK          ║
╚══════════════════════════════════════════════════════════════════╝

Bot de Discord que scrapea ofertas de empleo reales de LinkedIn,
Remotive y RemoteOK, las analiza con IA (Groq/Llama3) contra el
CV del candidato y envía las más relevantes a Discord.

Autor: David Rico Chica
Stack: Python 3.10+ | discord.py | Groq SDK | SQLite3 | BeautifulSoup4
"""

# ──────────────────────────────────────────────────────────────────
# IMPORTS
# ──────────────────────────────────────────────────────────────────
import os
import re
import json
import time
import logging
import sqlite3
import random
from datetime import datetime, timezone
from html import unescape

import requests
from bs4 import BeautifulSoup
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from groq import Groq

from keep_alive import keep_alive

# ──────────────────────────────────────────────────────────────────
# CONFIGURACIÓN DE ENTORNO
# ──────────────────────────────────────────────────────────────────
load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# ──────────────────────────────────────────────────────────────────
# SISTEMA DE LOGS
# ──────────────────────────────────────────────────────────────────
logger = logging.getLogger("JobBot")
logger.setLevel(logging.DEBUG)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)

formatter = logging.Formatter(
    fmt="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# ──────────────────────────────────────────────────────────────────
# CONSTANTES
# ──────────────────────────────────────────────────────────────────
GROQ_MODEL = "llama-3.1-8b-instant"
MATCH_THRESHOLD = 60
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ofertas.db")

# ── Perfil del candidato basado en el CV real de David Rico Chica ─
CANDIDATE_PROFILE = """
PERFIL DEL CANDIDATO — David Rico Chica
========================================
- Nivel: Junior / Recién titulado (CFGS DAM).
- Ubicación: Jaén (Torredelcampo), España.
- Modalidad preferida: 100% Remoto o Híbrido.
- Idiomas: Español nativo, Inglés B1.

EDUCACIÓN:
- Bachillerato Tecnológico (IES Miguel Sánchez López, Torredelcampo).
- CFGS Desarrollo de Aplicaciones Multiplataforma — DAM (IES Virgen del Carmen, Jaén, 2023-2025).

EXPERIENCIA PROFESIONAL:
- Prácticas Desarrollador Angular en ISR, Jaén (04/2024 – 06/2024).
- Prácticas Desarrollador Angular en INNOVASUR, Jaén (11/2024 – 02/2025).
  → Desarrollo con Angular, NestJS y MySQL. Automatización con n8n. Gestión interna de apps empresariales.
- Prácticas Desarrollador Full-Stack en Sicnova, Linares/Jaén (10/2025 – 12/2025).

HABILIDADES TÉCNICAS:
- Lenguajes: Java, JavaScript, Kotlin, Python.
- Frontend: React, HTML5, CSS3, Angular, Tailwind.
- Backend: Spring Boot, Ktor, NestJS, Node.js.
- Bases de datos: MySQL.
- Herramientas: Docker, Git, GitHub, n8n, Postman.

PROYECTOS DESTACADOS:
- Scraper_Mercadona_Dia_Carrefour: App de scraping de supermercados con APIs, pandas y CSV. Sistema de favoritos.
- TFG_DAM: App full-stack con Angular, Tailwind, NestJS, MySQL y Firebase Auth. Scraper Python para precios de Mercadona y DIA.

INTERESES:
- Ciberseguridad, IoT (Arduino, Raspberry Pi).
- Automatización, Backend, Desarrollo Full-Stack.

CERTIFICACIONES (OpenWebinars):
- Probando APIs con Postman.
- Curso de HTML5 y CSS3.
- Fundamentos de Angular.
"""

SYSTEM_PROMPT = (
    "Eres un reclutador técnico experto. Evalúa la siguiente oferta de trabajo "
    "frente al perfil de este candidato:\n\n"
    f"{CANDIDATE_PROFILE}\n\n"
    "REGLAS DE EVALUACIÓN:\n"
    "- Si la oferta pide 4+ años de experiencia comercial o nivel Senior, penaliza fuerte (score bajo).\n"
    "- Si es remoto/híbrido y encaja con las tecnologías del candidato, bonifica.\n"
    "- Si requiere idiomas que el candidato no domina (alemán, francés, etc.), penaliza.\n"
    "- Si es para perfiles junior o no pide experiencia mínima alta, bonifica.\n"
    "- Valora la ubicación: España o remoto global es ideal.\n\n"
    'Devuelve ÚNICAMENTE un objeto JSON válido con esta estructura exacta:\n'
    '{"titulo_oferta": "", "match_score": [número del 0 al 100], '
    '"pros": "[una frase corta]", "contras": "[una frase corta]", '
    '"remoto": [true o false]}'
)

# Palabras clave de búsqueda adaptadas al perfil del CV
SEARCH_QUERIES = [
    "junior developer",
    "junior backend",
    "junior fullstack",
    "desarrollador junior",
    "python junior",
    "angular junior",
    "junior software",
]

# Colores para los Embeds según el score
EMBED_COLORS = {
    "high": 0x2ECC71,    # Verde — match >= 80
    "medium": 0xF39C12,  # Naranja — match >= 60
    "low": 0xE74C3C,     # Rojo — match < 60
}

# Headers comunes para HTTP requests
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/json",
}


# ══════════════════════════════════════════════════════════════════
# MÓDULO: BASE DE DATOS (SQLite3)
# ══════════════════════════════════════════════════════════════════

def db_init() -> None:
    """Inicializa la base de datos SQLite y crea la tabla si no existe."""
    logger.info("🗄️  Inicializando base de datos en: %s", DB_PATH)
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS ofertas_procesadas (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                url         TEXT    UNIQUE NOT NULL,
                titulo      TEXT,
                fuente      TEXT,
                match_score INTEGER,
                enviada     INTEGER DEFAULT 0,
                fecha       TEXT    NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()
        logger.info("🗄️  Base de datos inicializada correctamente.")
    except sqlite3.Error as e:
        logger.error("❌ Error al inicializar la base de datos: %s", e)


def db_url_exists(url: str) -> bool:
    """Comprueba si una URL ya fue procesada anteriormente."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM ofertas_procesadas WHERE url = ?", (url,))
        exists = cursor.fetchone() is not None
        conn.close()
        return exists
    except sqlite3.Error as e:
        logger.error("❌ Error al consultar la BD: %s", e)
        return False


def db_save_url(url: str, titulo: str, fuente: str, match_score: int, enviada: bool) -> None:
    """Guarda una URL procesada en la base de datos."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT OR IGNORE INTO ofertas_procesadas (url, titulo, fuente, match_score, enviada, fecha)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                url,
                titulo,
                fuente,
                match_score,
                1 if enviada else 0,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        conn.close()
        logger.debug("💾 URL guardada en BD: %s [%s] (score=%d)", titulo[:50], fuente, match_score)
    except sqlite3.Error as e:
        logger.error("❌ Error al guardar en BD: %s", e)


# ══════════════════════════════════════════════════════════════════
# MÓDULO: SCRAPERS REALES
# ══════════════════════════════════════════════════════════════════

def _limpiar_html(texto: str) -> str:
    """Limpia tags HTML y devuelve texto plano."""
    if not texto:
        return ""
    soup = BeautifulSoup(texto, "html.parser")
    text = soup.get_text(separator=" ", strip=True)
    text = unescape(text)
    # Quitar espacios múltiples
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:2000]  # Limitar longitud para no saturar el prompt de Groq


# ── 1. LINKEDIN (Guest API pública) ─────────────────────────────

def scraper_linkedin(query: str = "junior developer", location: str = "Spain", max_results: int = 10) -> list[dict]:
    """
    Scrapea ofertas de LinkedIn usando el endpoint público guest.
    No requiere autenticación.
    f_WT=2 filtra por trabajos remotos.
    """
    logger.info("🔵 [LinkedIn] Buscando: '%s' en '%s'...", query, location)
    ofertas = []

    try:
        url = (
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={requests.utils.quote(query)}"
            f"&location={requests.utils.quote(location)}"
            "&f_WT=2"  # Remoto
            "&start=0"
        )

        response = requests.get(url, headers=HTTP_HEADERS, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        cards = soup.find_all("div", class_="base-card")

        for card in cards[:max_results]:
            try:
                title_el = card.find("h3")
                company_el = card.find("h4")
                link_el = card.find("a", class_="base-card__full-link")
                location_el = card.find("span", class_="job-search-card__location")

                titulo = title_el.get_text(strip=True) if title_el else "Sin título"
                empresa = company_el.get_text(strip=True) if company_el else "Desconocida"
                oferta_url = link_el["href"].split("?")[0] if link_el else None
                ubicacion = location_el.get_text(strip=True) if location_el else ""

                if not oferta_url:
                    continue

                ofertas.append({
                    "titulo": f"{titulo} — {empresa}",
                    "url": oferta_url,
                    "descripcion": f"Puesto: {titulo}. Empresa: {empresa}. Ubicación: {ubicacion}. Modalidad: Remoto. Fuente: LinkedIn.",
                    "fuente": "LinkedIn",
                })
            except Exception as e:
                logger.debug("   ⚠️ Error parseando card LinkedIn: %s", e)
                continue

        logger.info("🔵 [LinkedIn] Encontradas %d ofertas.", len(ofertas))

    except requests.RequestException as e:
        logger.warning("⚠️  [LinkedIn] Error de red: %s", e)
    except Exception as e:
        logger.error("❌ [LinkedIn] Error inesperado: %s", e)

    return ofertas


# ── 2. JOBICY (API JSON pública — 100% gratis para candidatos) ───

def scraper_jobicy(max_results: int = 15) -> list[dict]:
    """
    Usa la API pública de Jobicy para obtener ofertas remotas.
    Endpoint: https://jobicy.com/api/v2/remote-jobs
    100% gratuito para buscar y aplicar. Las empresas pagan por publicar.
    """
    logger.info("🟣 [Jobicy] Buscando ofertas remotas...")
    ofertas = []

    # Hacer varias búsquedas con diferentes tags
    tags_to_search = ["developer", "python", "javascript", "backend", "fullstack"]

    for tag in tags_to_search:
        if len(ofertas) >= max_results:
            break

        try:
            url = f"https://jobicy.com/api/v2/remote-jobs?count=20&tag={tag}"
            response = requests.get(url, headers=HTTP_HEADERS, timeout=15)
            response.raise_for_status()

            data = response.json()
            jobs = data.get("jobs", [])

            for job in jobs:
                try:
                    titulo = job.get("jobTitle", "Sin título")
                    empresa = job.get("companyName", "Desconocida")
                    job_url = job.get("url", "")
                    description_html = job.get("jobDescription", "")
                    excerpt = job.get("jobExcerpt", "")
                    job_level = job.get("jobLevel", "")
                    job_geo = job.get("jobGeo", "")
                    job_type = job.get("jobType", [])

                    if not job_url:
                        continue

                    # Excluir niveles muy altos
                    level_lower = job_level.lower() if job_level else ""
                    if any(s in level_lower for s in ["director", "vp", "executive", "principal"]):
                        continue

                    descripcion = _limpiar_html(description_html)
                    type_str = ", ".join(job_type) if isinstance(job_type, list) else str(job_type)

                    ofertas.append({
                        "titulo": f"{titulo} — {empresa}",
                        "url": job_url,
                        "descripcion": (
                            f"Puesto: {titulo}. Empresa: {empresa}. "
                            f"Ubicación: {job_geo or 'Remote'}. "
                            f"Nivel: {job_level or 'No especificado'}. "
                            f"Tipo: {type_str}. {descripcion[:800]}"
                        ),
                        "fuente": "Jobicy",
                    })

                    if len(ofertas) >= max_results:
                        break

                except Exception as e:
                    logger.debug("   ⚠️ Error parseando job Jobicy: %s", e)
                    continue

            time.sleep(random.uniform(0.5, 1.0))  # Rate limiting entre búsquedas

        except requests.RequestException as e:
            logger.warning("⚠️  [Jobicy] Error de red buscando '%s': %s", tag, e)
        except Exception as e:
            logger.error("❌ [Jobicy] Error inesperado: %s", e)

    # Deduplicar dentro de Jobicy
    urls_vistas = set()
    ofertas_unicas = []
    for o in ofertas:
        if o["url"] not in urls_vistas:
            urls_vistas.add(o["url"])
            ofertas_unicas.append(o)

    logger.info("🟣 [Jobicy] Encontradas %d ofertas relevantes.", len(ofertas_unicas))
    return ofertas_unicas[:max_results]


# ── 3. HIMALAYAS.APP (API JSON pública — 100% gratis) ────────────

def scraper_himalayas(max_results: int = 15) -> list[dict]:
    """
    Usa la API pública de Himalayas.app para obtener ofertas de desarrollo remoto.
    Endpoint: https://himalayas.app/jobs/api
    100% gratuito para buscar y aplicar.
    """
    logger.info("🏔️  [Himalayas] Buscando ofertas de desarrollo remoto...")
    ofertas = []

    try:
        url = "https://himalayas.app/jobs/api?limit=50&categories=development"
        response = requests.get(url, headers=HTTP_HEADERS, timeout=15)
        response.raise_for_status()

        data = response.json()
        jobs = data.get("jobs", [])

        junior_keywords = [
            "junior", "jr", "entry", "intern", "graduate", "trainee",
            "associate", "early career", "python", "angular", "java",
            "javascript", "fullstack", "full-stack", "backend", "node",
            "react", "nestjs", "developer", "engineer", "spring",
        ]

        for job in jobs:
            try:
                titulo = job.get("title", "Sin título")
                empresa = job.get("companyName", "Desconocida")
                seniority = job.get("seniority", [])
                description_html = job.get("description", "")
                excerpt = job.get("excerpt", "")
                categories = job.get("categories", [])
                locations = job.get("locationRestrictions", [])
                app_link = job.get("applicationLink", "")
                guid = job.get("guid", "")

                # Construir URL — usar applicationLink o guid como fallback
                job_url = app_link if app_link else f"https://himalayas.app/jobs/{guid}" if guid else ""
                if not job_url:
                    continue

                # Filtrar por relevancia
                texto_lower = (titulo + " " + excerpt + " " + description_html + " " + " ".join(categories)).lower()
                is_relevant = any(kw in texto_lower for kw in junior_keywords)

                # Excluir si es explícitamente Director/Manager/VP
                seniority_str = " ".join(s.lower() for s in seniority) if seniority else ""
                if any(s in seniority_str for s in ["director", "manager", "vp", "principal"]):
                    continue

                if not is_relevant:
                    if "senior" not in seniority_str:
                        tech_match = any(t in texto_lower for t in ["python", "angular", "java", "react", "node", "docker", "spring"])
                        if tech_match:
                            is_relevant = True

                if not is_relevant:
                    continue

                descripcion = _limpiar_html(description_html)
                location_str = ", ".join(locations[:3]) if locations else "Remote / Worldwide"

                ofertas.append({
                    "titulo": f"{titulo} — {empresa}",
                    "url": job_url,
                    "descripcion": f"Puesto: {titulo}. Empresa: {empresa}. Ubicación: {location_str}. Nivel: {', '.join(seniority) if seniority else 'No especificado'}. {descripcion[:800]}",
                    "fuente": "Himalayas",
                })

                if len(ofertas) >= max_results:
                    break

            except Exception as e:
                logger.debug("   ⚠️ Error parseando job Himalayas: %s", e)
                continue

        logger.info("🏔️  [Himalayas] Encontradas %d ofertas relevantes.", len(ofertas))

    except requests.RequestException as e:
        logger.warning("⚠️  [Himalayas] Error de red: %s", e)
    except Exception as e:
        logger.error("❌ [Himalayas] Error inesperado: %s", e)

    return ofertas


# ── FUNCIÓN PRINCIPAL DE SCRAPING ────────────────────────────────

def obtener_todas_las_ofertas() -> list[dict]:
    """
    Ejecuta todos los scrapers y combina los resultados.
    Todas las fuentes son 100% gratuitas para candidatos:
      1. LinkedIn (aplicación directa gratuita)
      2. Jobicy (API pública, aplicación gratuita)
      3. Himalayas.app (API pública, aplicación gratuita)
    """
    logger.info("=" * 60)
    logger.info("🌐 INICIANDO SCRAPING DE TODAS LAS FUENTES (100%% GRATIS)")
    logger.info("=" * 60)

    todas_las_ofertas = []

    # 1. LinkedIn — Múltiples búsquedas
    queries_linkedin = random.sample(SEARCH_QUERIES, min(2, len(SEARCH_QUERIES)))
    for query in queries_linkedin:
        ofertas = scraper_linkedin(query=query, location="Spain")
        todas_las_ofertas.extend(ofertas)
        time.sleep(random.uniform(1.5, 3.0))  # Rate limiting

    # 2. Jobicy — API pública de empleo remoto
    ofertas = scraper_jobicy(max_results=15)
    todas_las_ofertas.extend(ofertas)
    time.sleep(random.uniform(1.0, 2.0))

    # 3. Himalayas.app — API pública de empleo remoto
    ofertas = scraper_himalayas(max_results=15)
    todas_las_ofertas.extend(ofertas)

    # Deduplicar por URL
    urls_vistas = set()
    ofertas_unicas = []
    for oferta in todas_las_ofertas:
        url_normalizada = oferta["url"].split("?")[0].rstrip("/")
        if url_normalizada not in urls_vistas:
            urls_vistas.add(url_normalizada)
            ofertas_unicas.append(oferta)

    logger.info("=" * 60)
    logger.info(
        "🌐 SCRAPING COMPLETADO — %d ofertas únicas de %d totales",
        len(ofertas_unicas), len(todas_las_ofertas),
    )
    logger.info("=" * 60)

    return ofertas_unicas


# ══════════════════════════════════════════════════════════════════
# MÓDULO: INTELIGENCIA ARTIFICIAL (Groq API)
# ══════════════════════════════════════════════════════════════════

def analizar_oferta_con_groq(descripcion: str) -> dict | None:
    """
    Envía la descripción de una oferta a Groq (Llama3) para
    obtener un análisis de compatibilidad con el CV en formato JSON.
    """
    if not GROQ_API_KEY:
        logger.error("❌ GROQ_API_KEY no configurada. Abortando análisis.")
        return None

    logger.debug("🧠 Enviando a Groq (modelo: %s)...", GROQ_MODEL)

    try:
        client = Groq(api_key=GROQ_API_KEY)

        chat_completion = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Oferta de trabajo:\n{descripcion[:1500]}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=512,
        )

        raw_response = chat_completion.choices[0].message.content
        logger.debug("🧠 Respuesta cruda de Groq: %s", raw_response)

        resultado = json.loads(raw_response)

        # Validar campos requeridos
        required_keys = {"titulo_oferta", "match_score", "pros", "contras", "remoto"}
        if not required_keys.issubset(resultado.keys()):
            missing = required_keys - resultado.keys()
            logger.warning("⚠️  Respuesta de Groq incompleta. Faltan: %s", missing)
            return None

        # Asegurar tipos correctos
        resultado["match_score"] = int(resultado["match_score"])
        resultado["remoto"] = bool(resultado["remoto"])

        logger.info(
            "🧠 Score: %d | Remoto: %s | Título: %s",
            resultado["match_score"],
            resultado["remoto"],
            resultado["titulo_oferta"][:60],
        )
        return resultado

    except json.JSONDecodeError as e:
        logger.error("❌ Error al parsear JSON de Groq: %s", e)
        return None
    except Exception as e:
        logger.error("❌ Error inesperado al contactar Groq: %s", e)
        return None


# ══════════════════════════════════════════════════════════════════
# MÓDULO: BOT DE DISCORD
# ══════════════════════════════════════════════════════════════════

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)


# ── Vista con botón para abrir la URL de la oferta ───────────────

class OfertaButton(discord.ui.View):
    """Vista con un botón que abre la URL de la oferta en el navegador."""

    def __init__(self, url: str):
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label="🔗 Ver Oferta Completa",
                style=discord.ButtonStyle.link,
                url=url,
            )
        )


# ── Construir Embed ──────────────────────────────────────────────

def construir_embed(oferta: dict, analisis: dict) -> discord.Embed:
    """Construye un Embed de Discord visualmente atractivo con los datos."""

    score = analisis["match_score"]

    if score >= 80:
        color = EMBED_COLORS["high"]
        score_emoji = "🟢"
    elif score >= 60:
        color = EMBED_COLORS["medium"]
        score_emoji = "🟡"
    else:
        color = EMBED_COLORS["low"]
        score_emoji = "🔴"

    barra = "█" * (score // 10) + "░" * (10 - score // 10)
    remoto_label = "✅ Sí, 100% Remoto" if analisis["remoto"] else "❌ No / Híbrido"

    # Icono de fuente
    fuente = oferta.get("fuente", "Desconocida")
    fuente_icons = {
        "LinkedIn": "🔵 LinkedIn",
        "Jobicy": "🟣 Jobicy",
        "Himalayas": "🏔️ Himalayas",
    }
    fuente_label = fuente_icons.get(fuente, f"📌 {fuente}")

    embed = discord.Embed(
        title=f"📋 {oferta['titulo'][:100]}",
        description=(
            f"```\n{barra}  {score}/100\n```\n"
            f"{score_emoji} **Match Score:** `{score}%`\n"
            f"🌍 **Remoto:** {remoto_label}\n"
            f"📡 **Fuente:** {fuente_label}"
        ),
        color=color,
        timestamp=datetime.now(timezone.utc),
    )

    embed.add_field(name="✅ Pros", value=f"```{analisis['pros'][:200]}```", inline=True)
    embed.add_field(name="⚠️ Contras", value=f"```{analisis['contras'][:200]}```", inline=True)

    desc_preview = oferta["descripcion"][:300]
    if len(oferta["descripcion"]) > 300:
        desc_preview += "..."
    embed.add_field(name="📝 Descripción", value=desc_preview, inline=False)

    embed.set_footer(
        text="🤖 Job Assistant by David Rico • Groq + Llama3",
        icon_url="https://cdn.discordapp.com/embed/avatars/0.png",
    )

    return embed


# ── Lógica principal de comprobación ─────────────────────────────

async def comprobar_ofertas(channel: discord.TextChannel) -> int:
    """
    Ejecuta el ciclo completo:
    1. Scrapear ofertas reales de LinkedIn, Remotive y RemoteOK
    2. Filtrar las ya procesadas (BD)
    3. Analizar con Groq contra el CV
    4. Enviar las que superen el umbral

    Retorna la cantidad de ofertas enviadas.
    """
    logger.info("🚀 INICIANDO CICLO DE COMPROBACIÓN DE OFERTAS")

    ofertas = obtener_todas_las_ofertas()
    enviadas = 0
    analizadas = 0
    ya_procesadas = 0

    for oferta in ofertas:
        url = oferta["url"]
        titulo = oferta["titulo"]
        fuente = oferta.get("fuente", "Desconocida")

        # 1. Comprobar si ya fue procesada
        if db_url_exists(url):
            ya_procesadas += 1
            continue

        # 2. Analizar con Groq
        analisis = analizar_oferta_con_groq(oferta["descripcion"])
        analizadas += 1

        # Rate limit Groq (free tier = 30 RPM)
        time.sleep(2.5)

        if analisis is None:
            logger.warning("⚠️  No se pudo analizar: %s [%s]", titulo[:50], fuente)
            db_save_url(url, titulo, fuente, match_score=-1, enviada=False)
            continue

        score = analisis["match_score"]

        # 3. Decidir si enviar o descartar
        if score >= MATCH_THRESHOLD:
            logger.info("✅ ACEPTADA (score=%d): %s [%s]", score, titulo[:50], fuente)

            embed = construir_embed(oferta, analisis)
            view = OfertaButton(url=url)

            try:
                await channel.send(embed=embed, view=view)
                enviadas += 1
            except discord.DiscordException as e:
                logger.error("❌ Error al enviar embed: %s", e)

            db_save_url(url, titulo, fuente, match_score=score, enviada=True)
        else:
            logger.info("❌ DESCARTADA (score=%d): %s [%s]", score, titulo[:50], fuente)
            db_save_url(url, titulo, fuente, match_score=score, enviada=False)

    logger.info("=" * 60)
    logger.info(
        "🏁 CICLO COMPLETADO — %d enviadas | %d analizadas | %d ya procesadas | %d total scrapeadas",
        enviadas, analizadas, ya_procesadas, len(ofertas),
    )
    logger.info("=" * 60)

    return enviadas


# ── Task Loop: cada 20 minutos ───────────────────────────────────

@tasks.loop(minutes=20)
async def ciclo_automatico():
    """Tarea programada que se ejecuta cada 20 minutos."""
    logger.info("⏰ Task loop disparado (cada 20 minutos).")

    if not CHANNEL_ID:
        logger.error("❌ CHANNEL_ID no configurado en .env. Abortando ciclo.")
        return

    try:
        channel = bot.get_channel(int(CHANNEL_ID))
        if channel is None:
            channel = await bot.fetch_channel(int(CHANNEL_ID))
    except Exception as e:
        logger.error("❌ No se pudo obtener el canal %s: %s", CHANNEL_ID, e)
        return

    await comprobar_ofertas(channel)


@ciclo_automatico.before_loop
async def antes_del_loop():
    """Espera a que el bot esté listo antes de iniciar el loop."""
    logger.info("⏳ Esperando a que el bot esté listo para iniciar el loop...")
    await bot.wait_until_ready()
    logger.info("✅ Bot listo. El loop automático comenzará ahora.")


# ── Eventos del Bot ──────────────────────────────────────────────

@bot.event
async def on_ready():
    """Se ejecuta cuando el bot se conecta exitosamente a Discord."""
    logger.info("═" * 60)
    logger.info("🤖 BOT CONECTADO EXITOSAMENTE")
    logger.info("   Usuario:  %s", bot.user)
    logger.info("   ID:       %s", bot.user.id)
    logger.info("   Servers:  %d", len(bot.guilds))
    logger.info("   Latencia: %.2f ms", bot.latency * 1000)
    logger.info("═" * 60)

    # Establecer estado del bot
    activity = discord.Activity(
        type=discord.ActivityType.watching,
        name="ofertas de empleo 🔍",
    )
    await bot.change_presence(status=discord.Status.online, activity=activity)

    # Arrancar el loop automático
    if not ciclo_automatico.is_running():
        ciclo_automatico.start()
        logger.info("⏰ Loop automático de 4 horas iniciado.")


# ── Comando Manual: !probar ──────────────────────────────────────

@bot.command(name="probar")
async def cmd_probar(ctx: commands.Context):
    """
    Comando manual para forzar la comprobación de ofertas.
    Uso: !probar
    """
    logger.info("🔧 Comando !probar ejecutado por %s en #%s", ctx.author, ctx.channel.name)

    # Mensaje de espera
    wait_embed = discord.Embed(
        title="⏳ Buscando ofertas de empleo...",
        description=(
            "Scrapeando **LinkedIn**, **Remotive** y **RemoteOK**...\n"
            "Analizando cada oferta contra tu CV con **Groq AI**.\n\n"
            "⏱️ Esto puede tardar 1-3 minutos. Por favor, espera..."
        ),
        color=0x3498DB,
    )
    wait_embed.set_footer(text="🤖 Job Assistant by David Rico")
    wait_msg = await ctx.send(embed=wait_embed)

    # Ejecutar la comprobación en el canal actual
    enviadas = await comprobar_ofertas(ctx.channel)

    # Actualizar el mensaje de espera con el resultado
    if enviadas > 0:
        done_embed = discord.Embed(
            title="✅ Análisis completado",
            description=(
                f"Se encontraron **{enviadas}** oferta(s) relevantes (score ≥ {MATCH_THRESHOLD}).\n"
                "Revisa los mensajes de arriba 👆"
            ),
            color=0x2ECC71,
        )
    else:
        done_embed = discord.Embed(
            title="📭 Análisis completado",
            description=(
                "No se encontraron nuevas ofertas que superen el umbral "
                f"de compatibilidad (score ≥ {MATCH_THRESHOLD}).\n\n"
                "*Puede que ya se hayan procesado todas, o que no haya ofertas junior disponibles ahora.*"
            ),
            color=0x95A5A6,
        )
    done_embed.set_footer(text="🤖 Job Assistant by David Rico")

    try:
        await wait_msg.edit(embed=done_embed)
    except discord.DiscordException:
        await ctx.send(embed=done_embed)


# ── Comando: !reset ──────────────────────────────────────────────

@bot.command(name="reset")
async def cmd_reset(ctx: commands.Context):
    """
    Resetea la base de datos para volver a analizar todas las ofertas.
    Uso: !reset
    """
    logger.info("🔧 Comando !reset ejecutado por %s", ctx.author)
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("DELETE FROM ofertas_procesadas")
        conn.commit()
        conn.close()
        await ctx.send(embed=discord.Embed(
            title="🗑️ Base de datos reseteada",
            description="Todas las ofertas procesadas han sido eliminadas.\nUsa `!probar` para volver a analizar.",
            color=0xE74C3C,
        ))
    except Exception as e:
        await ctx.send(f"❌ Error al resetear: {e}")


# ── Comando: !stats ──────────────────────────────────────────────

@bot.command(name="stats")
async def cmd_stats(ctx: commands.Context):
    """
    Muestra estadísticas de ofertas procesadas.
    Uso: !stats
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM ofertas_procesadas")
        total = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM ofertas_procesadas WHERE enviada = 1")
        enviadas = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM ofertas_procesadas WHERE match_score >= 0 AND enviada = 0")
        descartadas = cursor.fetchone()[0]

        cursor.execute("SELECT fuente, COUNT(*) FROM ofertas_procesadas GROUP BY fuente")
        por_fuente = cursor.fetchall()

        cursor.execute("SELECT AVG(match_score) FROM ofertas_procesadas WHERE match_score >= 0")
        avg_score = cursor.fetchone()[0] or 0

        conn.close()

        fuentes_text = "\n".join(f"  • **{f}**: {c} ofertas" for f, c in por_fuente) or "  Sin datos"

        embed = discord.Embed(
            title="📊 Estadísticas del Bot",
            description=(
                f"📋 **Total procesadas:** {total}\n"
                f"✅ **Enviadas (score ≥ {MATCH_THRESHOLD}):** {enviadas}\n"
                f"❌ **Descartadas:** {descartadas}\n"
                f"📈 **Score promedio:** {avg_score:.0f}\n\n"
                f"📡 **Por fuente:**\n{fuentes_text}"
            ),
            color=0x3498DB,
        )
        embed.set_footer(text="🤖 Job Assistant by David Rico")
        await ctx.send(embed=embed)

    except Exception as e:
        await ctx.send(f"❌ Error al obtener stats: {e}")


# ══════════════════════════════════════════════════════════════════
# MODO TEST (sin Discord) — para probar scrapers + Groq aislados
# ══════════════════════════════════════════════════════════════════

def test_sin_discord():
    """
    Ejecuta los scrapers y Groq sin necesidad de Discord.
    Ideal para testing en el IDE.
    """
    logger.info("🧪 MODO TEST — Ejecutando sin Discord")

    # Inicializar BD
    db_init()

    # Scraping
    ofertas = obtener_todas_las_ofertas()

    if not ofertas:
        logger.warning("⚠️  No se encontraron ofertas. Revisa tu conexión.")
        return

    # Analizar primeras 5 ofertas con Groq
    logger.info("🧠 Analizando hasta 5 ofertas con Groq...")
    for i, oferta in enumerate(ofertas[:5], 1):
        logger.info("─" * 50)
        logger.info("📄 Oferta #%d: %s [%s]", i, oferta["titulo"][:60], oferta["fuente"])

        if db_url_exists(oferta["url"]):
            logger.info("   ⏭️ Ya procesada, saltando.")
            continue

        analisis = analizar_oferta_con_groq(oferta["descripcion"])
        if analisis:
            score = analisis["match_score"]
            emoji = "✅" if score >= MATCH_THRESHOLD else "❌"
            logger.info(
                "   %s Score: %d | Remoto: %s | Pros: %s | Contras: %s",
                emoji, score, analisis["remoto"], analisis["pros"], analisis["contras"],
            )
            db_save_url(
                oferta["url"], oferta["titulo"], oferta["fuente"],
                match_score=score, enviada=score >= MATCH_THRESHOLD,
            )
        else:
            logger.warning("   ⚠️ No se pudo analizar esta oferta.")

        time.sleep(2.5)  # Rate limit Groq

    logger.info("=" * 60)
    logger.info("🧪 TEST COMPLETADO")
    logger.info("=" * 60)


# ══════════════════════════════════════════════════════════════════
# PUNTO DE ENTRADA
# ══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    logger.info("🔧 Validando configuración...")

    # Inicializar la base de datos siempre
    db_init()
    
    # Activar el servidor Flask para mantener el bot online en la nube
    keep_alive()

    if not DISCORD_TOKEN or DISCORD_TOKEN == "TU_TOKEN_DE_DISCORD_AQUI":
        logger.warning("⚠️  DISCORD_TOKEN no configurado — ejecutando en MODO TEST (sin Discord).")
        test_sin_discord()
    else:
        if not CHANNEL_ID or CHANNEL_ID == "TU_CHANNEL_ID_AQUI":
            logger.warning("⚠️  CHANNEL_ID no configurado. El loop automático no funcionará.")

        if not GROQ_API_KEY:
            logger.warning("⚠️  GROQ_API_KEY no configurada. El análisis con IA no funcionará.")

        logger.info("🔧 Configuración validada. Iniciando bot de Discord...")
        bot.run(DISCORD_TOKEN, log_handler=None)
