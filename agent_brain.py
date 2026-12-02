# agent_brain.py
# NOTE: This module is not used by the main CLI features.
# It is kept as a standalone Groq-powered agent for future use.
# Replaces ChatOllama (requires local Ollama server) with ChatGroq (cloud-based, no server needed).

import os
from langchain_groq import ChatGroq
try:
    from langchain.agents import create_tool_calling_agent, AgentExecutor
except ImportError:
    create_tool_calling_agent = None
    AgentExecutor = None
from langchain_core.prompts import ChatPromptTemplate
from tools.app_manager import install_application
from features.ai_router import (
    GROQ_MODELS as _ROUTER_GROQ_MODELS,
    call_feature as _router_call_feature,
    get_keys as _router_get_keys,
)

_groq_keys = _router_get_keys("groq", limit=2)
GROQ_API_KEY = _groq_keys[0] if _groq_keys else os.environ.get("GROQ_API_KEY", "")

# 1. LLM Setup (Groq - verified active model)
llm = ChatGroq(model=_ROUTER_GROQ_MODELS[0], temperature=0, api_key=GROQ_API_KEY or None)

# 2. Tools List
tools = [install_application]

# 3. Prompt Template (System Prompt)
prompt = ChatPromptTemplate.from_messages([
    ("system", "You are an advanced AI Agent named 'ALOA' capable of executing system commands. "
               "You have access to tools to install software. "
               "If a user asks to install something, use the install_application tool. "
               "Speak in Hinglish (Hindi + English mix)."),
    ("human", "{input}"),
    ("placeholder", "{agent_scratchpad}"),
])

# 4. Bind Tools & Executor (optional if legacy langchain.agents is absent)
agent = None
agent_executor = None
if create_tool_calling_agent and AgentExecutor and GROQ_API_KEY:
    agent = create_tool_calling_agent(llm, tools, prompt)
    agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)

def chat_with_aloa(user_input):
    if agent_executor is not None:
        try:
            response = agent_executor.invoke({"input": user_input})
            return response['output']
        except Exception:
            pass
    return _router_call_feature(
        "agent_brain",
        user_input,
        system_prompt=(
            "You are an advanced AI Agent named 'ALOA'. "
            "Speak in Hinglish (Hindi + English mix)."
        ),
        temperature=0.0,
        max_tokens=1024,
        title="ALOA Agent Brain",
    )