import os
from dotenv import load_dotenv

load_dotenv()

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
USE_PAID_API = os.getenv("USE_PAID_API", "false").lower() in ("true", "1", "yes")
PAID_API_KEY = os.getenv("PAID_API_KEY")
PAID_API_PROVIDER = os.getenv("PAID_API_PROVIDER")
