from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
import os


load_dotenv()

# model = init_chat_model(model="gemma-4-31b-it",
#                         model_provider="google_genai", 
#                         temperature=0.2, 
#                         max_output_tokens=1000)

model = init_chat_model(
  "groq:qwen/qwen3.8-27b",
    temperature=0.7,
    max_tokens=500,
    api_key=os.environ.get("GROQ_API_KEY"),
                        
                        )

