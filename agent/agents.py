from langchain.agents import create_agent
from .models import model
from .tools import menu, ingredient
from .prompts import AGENT_SYSTEM_PROMPT
from .objects import Answer
from dotenv import load_dotenv

load_dotenv()

agent = create_agent(model=model, 
                     system_prompt=AGENT_SYSTEM_PROMPT, 
                     tools=[menu, ingredient]
                     )


