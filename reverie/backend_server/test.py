"""
Author: Joon Sung Park (joonspk@stanford.edu)

File: test.py
Description: Test functions for GPT-5 Responses API.
"""
from openai import OpenAI
from utils import openai_api_key
import json
from pathlib import Path

# Load config - try multiple possible paths
possible_config_paths = [
  Path("../../openai_config.json"),  # Original relative path
  Path("openai_config.json"),       # Current directory
  Path(__file__).parent.parent.parent / "openai_config.json",  # Absolute from script location
]

config_path = None
for path in possible_config_paths:
  if path.exists():
    config_path = path
    break

if config_path is None:
  raise FileNotFoundError(f"Could not find openai_config.json in any of these locations: {[str(p.absolute()) for p in possible_config_paths]}")

with open(config_path, "r") as f:
  openai_config = json.load(f) 

client = OpenAI(api_key=openai_api_key)

def ChatGPT_request(prompt): 
  """
  Given a prompt, make a request to OpenAI Responses API and returns the response. 
  ARGS:
    prompt: a str prompt
  RETURNS: 
    a str of GPT-5's response. 
  """
  try: 
    response = client.responses.create(
      model=openai_config["model"],  # gpt-5-nano
      input=prompt,
      reasoning={"effort": "minimal"},  # Fast responses
      text={"verbosity": "low"}  # Low verbosity to save tokens
    )
    return response.output_text
  
  except Exception as e: 
    print(f"ChatGPT ERROR: {e}")
    return "ChatGPT ERROR"

prompt = """
---
Character 1: Maria Lopez is working on her physics degree and streaming games on Twitch to make some extra money. She visits Hobbs Cafe for studying and eating just about everyday.
Character 2: Klaus Mueller is writing a research paper on the effects of gentrification in low-income communities.

Past Context: 
138 minutes ago, Maria Lopez and Klaus Mueller were already conversing about conversing about Maria's research paper mentioned by Klaus This context takes place after that conversation.

Current Context: Maria Lopez was attending her Physics class (preparing for the next lecture) when Maria Lopez saw Klaus Mueller in the middle of working on his research paper at the library (writing the introduction).
Maria Lopez is thinking of initating a conversation with Klaus Mueller.
Current Location: library in Oak Hill College

(This is what is in Maria Lopez's head: Maria Lopez should remember to follow up with Klaus Mueller about his thoughts on her research paper. Beyond this, Maria Lopez doesn't necessarily know anything more about Klaus Mueller) 

(This is what is in Klaus Mueller's head: Klaus Mueller should remember to ask Maria Lopez about her research paper, as she found it interesting that he mentioned it. Beyond this, Klaus Mueller doesn't necessarily know anything more about Maria Lopez) 

Here is their conversation. 

Maria Lopez: "
---
Output the response to the prompt above in json. The output should be a list of list where the inner lists are in the form of ["<Name>", "<Utterance>"]. Output multiple utterances in ther conversation until the conversation comes to a natural conclusion.
Example output json:
{"output": "[["Jane Doe", "Hi!"], ["John Doe", "Hello there!"] ... ]"}
"""


print (ChatGPT_request(prompt))












