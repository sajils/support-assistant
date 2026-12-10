import os
from dotenv import load_dotenv
import anthropic


#load the key before creating the client
load_dotenv()

# the model is configurable , so it can be swapped without code chnages 

MODEL= os.environ.get("MODEL", "claude-sonnet-5-5")

# Automatic retires for tempory failures and timeout so call never hangs
client= anthropic.Anthropic(max_retries=3, timeout=60.0)

async_client = anthropic.AsyncAnthropic(max_retries=3, timeout=60.0)

FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "claude-haiku-5-5") or None