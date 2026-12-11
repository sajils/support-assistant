import os
from dotenv import load_dotenv
import anthropic


#load the key before creating the client
load_dotenv()

# the model is configurable , so it can be swapped without code chnages 

MODEL= os.environ.get("MODEL", "claude-sonnet-5-5")

# Automatic retires for tempory failures and timeout so call never hangs
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")

if LLM_PROVIDER == "bedrock":
    # Imported only when needed (requires: pip install "anthropic[bedrock]")
    from anthropic import AnthropicBedrock, AsyncAnthropicBedrock

    # Credentials come from the normal AWS chain (IAM role on ECS, or your AWS profile locally).
    # No API key is stored anywhere.
    AWS_REGION = os.environ.get("AWS_REGION", "eu-west-2")   # London
    client = AnthropicBedrock(aws_region=AWS_REGION, max_retries=3, timeout=60.0)
    async_client = AsyncAnthropicBedrock(aws_region=AWS_REGION, max_retries=3, timeout=60.0)
else:
    # Direct Anthropic API, using ANTHROPIC_API_KEY
    client = anthropic.Anthropic(max_retries=3, timeout=60.0)
    async_client = anthropic.AsyncAnthropic(max_retries=3, timeout=60.0)

async_client = anthropic.AsyncAnthropic(max_retries=3, timeout=60.0)

FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "claude-haiku-5-5") or None