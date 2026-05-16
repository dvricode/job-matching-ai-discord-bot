# 🤖 Asistente Inteligente de Búsqueda de Empleo (Discord Bot)

Un bot de Discord automatizado que busca ofertas de empleo en tiempo real, las analiza utilizando Inteligencia Artificial (Llama 3 vía Groq) y las compara con tu currículum para enviarte solo las vacantes que realmente encajan con tu perfil.

![Python](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python&logoColor=white)
![Discord](https://img.shields.io/badge/Discord.py-API-5865F2?style=for-the-badge&logo=discord&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-Llama_3-f55036?style=for-the-badge&logo=meta&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?style=for-the-badge&logo=sqlite&logoColor=white)

## ✨ Características Principales

- **Scraping Multi-Plataforma**: Extrae ofertas de trabajo 100% gratuitas y remotas desde **LinkedIn**, **Jobicy** y **Himalayas**.
- **Análisis con Inteligencia Artificial**: Utiliza el potente modelo *Llama-3.1-8b-instant* de Groq para leer la descripción del puesto y evaluarla contra un perfil de candidato predefinido (Junior Developer).
- **Puntuación de Match (Score)**: Clasifica las ofertas del 0 al 100. Solo envía al canal de Discord las ofertas que superen un umbral establecido (por defecto, > 60).
- **Pros y Contras Automáticos**: La IA extrae un resumen rápido de las ventajas e inconvenientes de cada puesto.
- **Sistema Anti-Duplicados**: Utiliza una base de datos local SQLite (`ofertas.db`) para recordar qué ofertas ya han sido procesadas y no enviar spam.
- **Alertas Visuales en Discord**: Envía mensajes mediante *Embeds* enriquecidos con botones directos para aplicar a la oferta. Colores dinámicos según la compatibilidad (Verde, Amarillo, Rojo).
- **Ejecución Automática**: Bucle integrado que busca nuevas ofertas periódicamente (cada 20 minutos).
- **Sistema "Keep Alive"**: Incluye un servidor web Flask (`keep_alive.py`) ideal para mantener el bot despierto en servicios de hosting en la nube (como Render o Replit) mediante pings externos.

## 🛠️ Stack Tecnológico

- **Lenguaje**: Python 3.10+
- **Librerías principales**: 
  - `discord.py` (Interacción con Discord)
  - `groq` (Conexión con la API de IA Llama 3)
  - `beautifulsoup4` & `requests` (Web Scraping y peticiones HTTP)
  - `python-dotenv` (Gestión de variables de entorno)
  - `Flask` (Servidor web Keep-Alive)
- **Base de Datos**: SQLite3 (Nativa de Python)

## 🚀 Instalación y Configuración Local

1. **Clona el repositorio** o descarga el código.
2. **Crea un entorno virtual** (opcional pero recomendado):
   ```bash
   python -m venv venv
   source venv/bin/activate  # En Linux/Mac
   venv\Scripts\activate     # En Windows
   ```
3. **Instala las dependencias**:
   ```bash
   pip install -r requirements.txt
   ```
4. **Configura las variables de entorno**:
   Abre el archivo `.env` (o créalo si no existe) y añade tus credenciales:
   ```ini
   DISCORD_TOKEN=tu_token_del_bot_de_discord
   CHANNEL_ID=id_del_canal_donde_enviar_ofertas
   GROQ_API_KEY=tu_api_key_de_groq
   ```
5. **Personaliza tu CV (Opcional)**:
   Abre `bot.py` y edita la constante `CANDIDATE_PROFILE` con tus datos, habilidades y experiencia para que la IA busque ofertas a tu medida.

## ⚙️ Uso

Para iniciar el bot, simplemente ejecuta:
```bash
python bot.py
```

El bot se conectará a Discord, mostrará un estado de "Viendo ofertas de empleo 🔍" y comenzará su ciclo de búsqueda automático. 
También puedes usar el comando manual `!probar` (si está configurado en tu código) directamente en Discord para forzar una búsqueda.

## ☁️ Despliegue en la Nube (24/7)

Este bot está preparado para ejecutarse de forma gratuita 24/7 en servicios en la nube. 
El archivo `keep_alive.py` levanta un mini servidor web. Puedes usar servicios como **UptimeRobot** para hacer ping a la URL de tu aplicación cada 5 minutos y evitar que el proceso entre en estado de suspensión (sleep mode).

## 👨‍💻 Autor

Desarrollado por **David Rico Chica**.
