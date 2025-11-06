"""
Author: Joon Sung Park (joonspk@stanford.edu)

File: gpt_structure.py
Description: Wrapper functions for calling OpenAI APIs.
"""

import json
from pathlib import Path
import time
import traceback
import signal
from openai import AzureOpenAI, OpenAI
from utils import openai_api_key, use_openai, api_model
from openai_cost_logger import DEFAULT_LOG_PATH
from persona.prompt_template.openai_logger_singleton import OpenAICostLogger_Singleton

# Try multiple possible paths for the config file
possible_config_paths = [
  Path("../../openai_config.json"),  # Original relative path
  Path("openai_config.json"),       # Current directory
  Path(__file__).parent.parent.parent.parent.parent / "openai_config.json",  # Absolute from script location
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

if not use_openai:
  # TODO: The 'openai.api_base' option isn't read in the client API. You will need to pass it when you instantiate the client, e.g. 'OpenAI(base_url=api_base)'
  # openai.api_base = api_base
  model = api_model

# from langchain.llms import Ollama
# from langchain.llms import OpenAI
# from langchain.llms import LlamaCpp
# from langchain.llms import GPT4All
# from langchain.chat_models import ChatAnthropic
# from langchain.embeddings import GPT4AllEmbeddings
# from langchain.callbacks.manager import CallbackManager
# from langchain.callbacks.streaming_stdout import StreamingStdOutCallbackHandler
# from langchain.llms import HuggingFacePipeline


# ============================================================================
# ################### [Set LLM] ###################
# ============================================================================



# def llm(prompt):
#   log = open("log.txt", "a")
#   log.write(f"Prompt @ {time.time()}: {prompt}\n")
#   api_url = "http://<instance-ip>:8000/generate"

#   payload = {
#       "inputs": [{"role": "user", "content": prompt}], 
#       "parameters": {"max_new_tokens": 25, "top_p": 0.9, "temperature": 0.6, "do_sample": True}
#   }
#   headers = {'Content-Type': 'application/json'}
#   response = requests.post(api_url, data=json.dumps(payload), headers=headers)
#   response = response.json()
#   log.write(f"Response @ {time.time()}: {response}\n")
#   log.close()

#   return response['text']

def setup_client(type: str, config: dict):
  """Setup the OpenAI client.

  Args:
      type (str): the type of client. Either "azure" or "openai".
      config (dict): the configuration for the client.

  Raises:
      ValueError: if the client is invalid.

  Returns:
      The client object created, either AzureOpenAI or OpenAI.
  """
  if type == "azure":
    client = AzureOpenAI(
      azure_endpoint=config["endpoint"],
      api_key=config["key"],
      api_version=config["api-version"],
      timeout=30.0,  # 30 second timeout for complex tasks
    )
  elif type == "openai":
    client = OpenAI(
      api_key=config["key"],
      timeout=30.0,  # 30 second timeout for complex tasks
    )
  else:
    raise ValueError("Invalid client")
  return client

if openai_config["client"] == "azure":
  client = setup_client("azure", {
    "endpoint": openai_config["model-endpoint"],
    "key": openai_config["model-key"],
    "api-version": openai_config["model-api-version"],
  })
elif openai_config["client"] == "openai":
  client = setup_client("openai", { "key": openai_config["model-key"] })

if openai_config["embeddings-client"] == "azure":  
  embeddings_client = setup_client("azure", {
    "endpoint": openai_config["embeddings-endpoint"],
    "key": openai_config["embeddings-key"],
    "api-version": openai_config["embeddings-api-version"],
  })
elif openai_config["embeddings-client"] == "openai":
  embeddings_client = setup_client("openai", { "key": openai_config["embeddings-key"] })
else:
  raise ValueError("Invalid embeddings client")

cost_logger = OpenAICostLogger_Singleton(
  experiment_name = openai_config["experiment-name"],
  log_folder = DEFAULT_LOG_PATH,
  cost_upperbound = openai_config["cost-upperbound"]
)


def temp_sleep(seconds=0.1):
  time.sleep(seconds)


class TimeoutError(Exception):
  pass


def timeout_handler(signum, frame):
  raise TimeoutError("Operation timed out")


def with_timeout(seconds):
  def decorator(func):
    def wrapper(*args, **kwargs):
      # Set up the timeout signal
      old_handler = signal.signal(signal.SIGALRM, timeout_handler)
      signal.alarm(seconds)
      
      try:
        result = func(*args, **kwargs)
        return result
      finally:
        # Reset the alarm and restore old handler
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    
    return wrapper
  return decorator


def ChatGPT_single_request(prompt):
  temp_sleep()
  print("--- ChatGPT_single_request() ---")
  print("Prompt:", prompt, flush=True)

  if openai_config["model"].startswith("gpt-5"):
    response = client.responses.create(
      model=openai_config["model"],
      input=prompt,
      reasoning={"effort": "minimal"},  # Fast responses
      text={"verbosity": "low"}  # Low verbosity to save tokens
    )
    content = response.output_text
  else:
    completion = client.chat.completions.create(
      model=openai_config["model"],
      messages=[{"role": "user", "content": prompt}]
    )
    content = completion.choices[0].message.content

  print("Response content:", content, flush=True)
  if content:
    content = content.strip("`").removeprefix("json").strip()
    return content
  else:
    print("Error: No message content from LLM.", flush=True)
    return ""

  # completion = openai.ChatCompletion.create(
  #   model= "gpt-3.5-turbo" if use_openai else model, 
  #   messages=[{"role": "user", "content": prompt}]
  # )
  # return completion["choices"][0]["message"]["content"]

  # try:
  #   response = llm( prompt)
  # except:
  #   print("Requested tokens exceed context window")
  #   ### TODO: Add map-reduce or splitter to handle this error.
  #   prompt = prompt.split(" ")[-1400:]
  #   prompt = str(' '.join(prompt))
  #   response = llm(prompt)
  #   response = response.json()
  # return response


def ChatGPT_request(prompt):
  """
  Given a prompt and a dictionary of GPT parameters, make a request to OpenAI
  server and returns the response. 
  ARGS:
    prompt: a str prompt
    gpt_parameter: a python dictionary with the keys indicating the names of  
                   the parameter and the values indicating the parameter 
                   values.   
  RETURNS: 
    a str of GPT-3's response. 
  """
  # temp_sleep()
  print("--- ChatGPT_request() ---")
  print("Prompt:", prompt, flush=True)
  print(f"Model: {openai_config['model']}", flush=True)

  try: 
    if openai_config["model"].startswith("gpt-5"):
      print("Making GPT-5 API call...", flush=True)
      
      @with_timeout(5)  # 5 second timeout
      def make_gpt5_request():
        return client.responses.create(
          model=openai_config["model"],
          input=prompt,
          reasoning={"effort": "minimal"},  # Fast responses
          text={"verbosity": "low"}  # Low verbosity to save tokens
        )
      
      try:
        response = make_gpt5_request()
        content = response.output_text
        print("GPT-5 API call completed!", flush=True)
      except TimeoutError:
        print("ERROR: GPT-5 API call timed out after 5 seconds", flush=True)
        raise Exception("API timeout - request took longer than 5 seconds")
      # TODO: Update cost logger for Responses API if needed
    else:
      print("Making standard API call...", flush=True)
      
      @with_timeout(5)  # 5 second timeout
      def make_standard_request():
        return client.chat.completions.create(
          model=openai_config["model"],
          messages=[{"role": "user", "content": prompt}]
        )
      
      try:
        completion = make_standard_request()
        content = completion.choices[0].message.content
        print("Standard API call completed!", flush=True)
      except TimeoutError:
        print("ERROR: Standard API call timed out after 5 seconds", flush=True)
        raise Exception("API timeout - request took longer than 5 seconds")
      
      cost_logger.update_cost(
        completion, input_cost=openai_config["model-costs"]["input"], output_cost=openai_config["model-costs"]["output"]
      )
    
    print("Response content:", content, flush=True)
    if content:
      content = content.strip("`").removeprefix("json").strip()
    return content
  
  except Exception as e: 
    print(f"Error: {e}", flush=True)
    traceback.print_exc()
    return "LLM ERROR"

def ChatGPT_structured_request(prompt, response_format):
  """
  Given a prompt and a dictionary of GPT parameters, make a request to OpenAI
  server and returns the response. 
  ARGS:
    prompt: a str prompt
    response_format: a Pydantic model that defines the desired response format.
  RETURNS: 
    a parsed object or "LLM ERROR" 
  """
  # temp_sleep()
  print("--- ChatGPT_structured_request() ---")
  print("Prompt:", prompt, flush=True)
  # Handle both Pydantic models and other types
  if hasattr(response_format, '__name__'):
    print(f"Response format: {response_format.__name__}", flush=True)
  else:
    print(f"Response format: {type(response_format).__name__} (value: {response_format})", flush=True)
  print(f"Model: {openai_config['model']}", flush=True)

  try: 
    if openai_config["model"].startswith("gpt-5"):
      print("Using GPT-5 model - creating schema...", flush=True)
      schema_start = time.time()
      schema = response_format.model_json_schema()
      schema = fix_schema_for_strict_mode(schema)
      schema_time = time.time() - schema_start
      print(f"Schema created in {schema_time:.3f}s, making API call...", flush=True)
      
      # Make API call without timeout wrapper (client already has 30s timeout)
      api_start = time.time()
      response = client.responses.create(
        model=openai_config["model"],
        input=prompt,
        reasoning={"effort": "minimal"},  # Minimal reasoning to save tokens for JSON output
        text={
          "verbosity": "low",  # Low verbosity to save tokens
          "format": {
            "type": "json_schema",
            "name": response_format.__name__,
            "strict": True,
            "schema": schema
          }
        },
        max_output_tokens=3000  # High limit for structured requests
      )
      api_time = time.time() - api_start
      
      print(f"API call completed in {api_time:.3f}s!", flush=True)
      print("Response output:", response.output_text, flush=True)
      
      import json
      
      # Check if response was truncated due to token limits
      if not response.output_text or response.output_text.strip() == "":
        print("Warning: Empty response, likely due to token limit exceeded", flush=True)
        return "LLM ERROR: Response truncated due to token limits"
      
      try:
        parsed_content = json.loads(response.output_text)
        return response_format.model_validate(parsed_content)
      except json.JSONDecodeError as e:
        print(f"JSON parsing failed. Response text: '{response.output_text[:200]}...'", flush=True)
        return "LLM ERROR: Invalid JSON response"
      except Exception as e:
        print(f"Model validation exception: {e}", flush=True)
        raise
        
    else:
      print("Using standard model - making structured API call...", flush=True)
      
      @with_timeout(5)  # 5 second timeout
      def make_standard_call():
        return client.beta.chat.completions.parse(
          model=openai_config["model"],
          response_format=response_format,
          messages=[{"role": "user", "content": prompt}]
        )
      
      try:
        completion = make_standard_call()
        print("API call completed!", flush=True)
        print("Response output:", completion.choices[0].message.content, flush=True)
      except TimeoutError:
        print("ERROR: API call timed out after 5 seconds", flush=True)
        raise Exception("API timeout - request took longer than 5 seconds")
      
      cost_logger.update_cost(
        completion,
        input_cost=openai_config["model-costs"]["input"],
        output_cost=openai_config["model-costs"]["output"],
      )

      message = completion.choices[0].message
      if message.parsed:
        return message.parsed
      if message.refusal:
        raise ValueError("Request refused: " + message.refusal)
      raise ValueError("No parsed content or refusal found.")

  except Exception as e:
    print(f"Error: {e}", flush=True)
    traceback.print_exc()
    print("Exiting immediately on failure for debugging.", flush=True)
    import sys
    sys.exit(1)


# def GPT4_safe_generate_response(
#   prompt,
#   example_output,
#   special_instruction,
#   repeat=3,
#   fail_safe_response="error",
#   func_validate=None,
#   func_clean_up=None,
#   verbose=False,
# ):
#   if func_validate and func_clean_up:
#     prompt = 'GPT-3 Prompt:\n"""\n' + prompt + '\n"""\n'
#     prompt += (
#       f"Output the response to the prompt above in json. {special_instruction}\n"
#     )
#     prompt += "Example output json:\n"
#     prompt += '{"output": "' + str(example_output) + '"}'

#     if verbose:
#       print("CHAT GPT PROMPT")
#       print(prompt)

#     for i in range(repeat):
#       try:
#         gpt4_response = GPT4_request(prompt)
#         if not gpt4_response:
#           raise Exception("No valid response from GPT-4.")
#         curr_gpt_response = gpt4_response.strip()
#         end_index = curr_gpt_response.rfind("}") + 1
#         curr_gpt_response = curr_gpt_response[:end_index]
#         curr_gpt_response = json.loads(curr_gpt_response)["output"]

#         if func_validate(curr_gpt_response, prompt=prompt):
#           return func_clean_up(curr_gpt_response, prompt=prompt)

#         if verbose:
#           print("---- repeat count: \n", i, curr_gpt_response)
#           print(curr_gpt_response)
#           print("~~~~")

#       except Exception as e:
#         print("ERROR:", e)

#   return False


def ChatGPT_safe_generate_response(
  prompt,
  example_output="",
  special_instruction="",
  repeat=3,
  fail_safe_response="error",
  func_validate=None,
  func_clean_up=None,
  verbose=False,
):
  if func_validate and func_clean_up:
    # prompt = 'GPT-3 Prompt:\n"""\n' + prompt + '\n"""\n'
    prompt = '"""\n' + prompt + '\n"""\n'
    if example_output or special_instruction:
      prompt += (
        f"Output the response to the prompt above in json. {special_instruction}\n"
      )
      if example_output:
        prompt += "Example output json:\n"
        prompt += '{"output": "' + str(example_output) + '"}'

    for i in range(repeat):
      print("Attempt", i + 1, flush=True)

      try:
        chatgpt_response = ChatGPT_request(prompt)
        if not chatgpt_response:
          raise Exception("Error: No valid response from LLM.")
        curr_gpt_response = chatgpt_response.strip()
        if example_output or special_instruction:
          end_index = curr_gpt_response.rfind("}") + 1
          curr_gpt_response = curr_gpt_response[:end_index]
          curr_gpt_response = json.loads(curr_gpt_response)["output"]

        if func_validate(curr_gpt_response, prompt=prompt):
          return curr_gpt_response, func_clean_up(curr_gpt_response, prompt=prompt)

      except Exception as e:
        print("Error:", e, flush=True)
        traceback.print_exc()

  print("Error: Fail safe triggered.", flush=True)
  return fail_safe_response


def ChatGPT_safe_generate_structured_response(
  prompt,
  response_format,
  example_output="",
  special_instruction="",
  repeat=3,
  fail_safe_response="error",
  func_validate=None,
  func_clean_up=None,
  verbose=False,
):
  if func_validate and func_clean_up:
    # prompt = 'GPT-3 Prompt:\n"""\n' + prompt + '\n"""\n'
    prompt = '"""\n' + prompt + '\n"""\n'
    if example_output or special_instruction:
      prompt += (
        f"Output the response to the prompt above in json. {special_instruction}\n"
      )
      if example_output:
        prompt += "Example output json:\n"
        prompt += str(example_output)

    if verbose:
      print("--- ChatGPT_safe_generate_structured_response() ---")
      print("LLM PROMPT")
      print(prompt, flush=True)

    for i in range(repeat):
      print("Attempt", i + 1, flush=True)

      try:
        curr_gpt_response = ChatGPT_structured_request(prompt, response_format)
        if not curr_gpt_response:
          raise ValueError("Error: No valid response from LLM.")

        if (
          not isinstance(curr_gpt_response, str)
          and func_validate(curr_gpt_response, prompt=prompt)
        ):
          result = func_clean_up(curr_gpt_response, prompt=prompt)
          return result
        else:
          print("Error: Response validation failed. Response:")
          print(curr_gpt_response, flush=True)

      except Exception as e:
        print("Error:", e, flush=True)
        traceback.print_exc()
        print("Exiting immediately on failure for debugging.", flush=True)
        import sys
        sys.exit(1)

  print("Error: Fail safe triggered.", flush=True)
  return fail_safe_response


# ============================================================================
# ###################[SECTION 2: ORIGINAL GPT-3 STRUCTURE] ###################
# ============================================================================
def GPT_request(prompt, gpt_parameter):
  """
  Given a prompt and a dictionary of GPT parameters, make a request to OpenAI
  server and returns the response. 
  ARGS:
    prompt: a str prompt
    gpt_parameter: a python dictionary with the keys indicating the names of  
                   the parameter and the values indicating the parameter 
                   values.   
  RETURNS: 
    a str of GPT-3's response. 
  """
  temp_sleep()

  try:
    if use_openai:
      if gpt_parameter["engine"].startswith("gpt-5"):
        response = client.responses.create(
          model=gpt_parameter["engine"],
          input=prompt,
          reasoning={"effort": "minimal"},  # Fast responses
          text={"verbosity": "low"},  # Low verbosity to save tokens
          max_output_tokens=max(gpt_parameter.get("max_tokens", 2000), 2000)  # Ensure minimum 2000 tokens for GPT requests
        )
        content = response.output_text
      else:
        messages = [{"role": "system", "content": prompt}]
        response = client.chat.completions.create(
          model=gpt_parameter["engine"],
          messages=messages,
          temperature=gpt_parameter["temperature"],
          max_tokens=gpt_parameter["max_tokens"],
          top_p=gpt_parameter["top_p"],
          frequency_penalty=gpt_parameter["frequency_penalty"],
          presence_penalty=gpt_parameter["presence_penalty"],
          stream=gpt_parameter["stream"],
          stop=gpt_parameter["stop"],
        )
        content = response.choices[0].message.content
    else:
      response = client.completions.create(model=model, prompt=prompt)
      content = response.choices[0].text

    print("Response output:", content, flush=True)
    return content

  except Exception as e:
    print("Error:", e, flush=True)
    traceback.print_exc()
    return "REQUEST ERROR"


def fix_schema_for_strict_mode(schema):
  """Recursively add additionalProperties: false to all objects in schema for strict mode"""
  if isinstance(schema, dict):
    if schema.get("type") == "object":
      schema["additionalProperties"] = False
    # Recursively fix nested schemas
    for key, value in schema.items():
      if key == "properties" and isinstance(value, dict):
        for prop_schema in value.values():
          fix_schema_for_strict_mode(prop_schema)
      elif key == "items" and isinstance(value, dict):
        fix_schema_for_strict_mode(value)
      elif isinstance(value, dict):
        fix_schema_for_strict_mode(value)
  return schema

def GPT_structured_request(prompt, gpt_parameter, response_format):
  """
  Given a prompt, a dictionary of GPT parameters, and a response format, make a request to OpenAI
  server and returns the response.
  ARGS:
    prompt: a str prompt
    gpt_parameter: a python dictionary with the keys indicating the names of
                   the parameter and the values indicating the parameter
                   values.
    response_format: a Pydantic model that defines the desired response format.
  RETURNS:
    a parsed object or "REQUEST ERROR"
  """
  temp_sleep()

  try:
    if use_openai:
      if gpt_parameter["engine"].startswith("gpt-5"):
        schema = response_format.model_json_schema()
        schema = fix_schema_for_strict_mode(schema)
        
        response = client.responses.create(
          model=gpt_parameter["engine"],
          input=prompt,
          reasoning={"effort": "minimal"},  # Minimal reasoning to save tokens for JSON output
          text={
            "verbosity": "low",  # Low verbosity to save tokens
            "format": {
              "type": "json_schema",
              "name": response_format.__name__,
              "strict": True,
              "schema": schema
            }
          },
          max_output_tokens=max(gpt_parameter.get("max_tokens", 3000), 3000)  # Ensure minimum 3000 tokens for structured requests
        )
        
        print("Response output:", response.output_text, flush=True)
        
        import json
        
        # Check if response was truncated due to token limits
        if not response.output_text or response.output_text.strip() == "":
          print("Warning: Empty response, likely due to token limit exceeded", flush=True)
          return "REQUEST ERROR: Response truncated due to token limits"
        
        try:
          parsed_content = json.loads(response.output_text)
          return response_format.model_validate(parsed_content)
        except json.JSONDecodeError as e:
          print(f"JSON parsing failed. Response text: '{response.output_text[:200]}...'", flush=True)
          return "REQUEST ERROR: Invalid JSON response"
        
      else:
        messages = [{"role": "system", "content": prompt}]
        response = client.beta.chat.completions.parse(
          model=gpt_parameter["engine"],
          messages=messages,
          response_format=response_format,
          temperature=gpt_parameter["temperature"],
          max_tokens=gpt_parameter["max_tokens"],
          top_p=gpt_parameter["top_p"],
          frequency_penalty=gpt_parameter["frequency_penalty"],
          presence_penalty=gpt_parameter["presence_penalty"],
          stop=gpt_parameter["stop"],
        )
        
        message = response.choices[0].message
        print("Response output:", str(message.parsed) if message.parsed else message.content, flush=True)

        if message.parsed:
          return message.parsed
        if message.refusal:
          raise ValueError("Request refused: " + message.refusal)
        raise ValueError("No parsed content or refusal found.")
    else:
      response = client.completions.create(model=model, prompt=prompt)
      return response.choices[0].text
      
  except Exception as e:
    print("Error:", e, flush=True)
    traceback.print_exc()
    return "REQUEST ERROR"


def generate_prompt(curr_input, prompt_lib_file='', prompt_template_str=''):
  """
  Takes in the current input (e.g. comment that you want to classifiy) and
  either the path to a prompt file or the prompt template string itself. The
  prompt file contains the raw str prompt that will be used, which contains the
  following substr: !<INPUT>! -- this function replaces this substr with the
  actual curr_input to produce the final promopt that will be sent to the GPT3
  server.

  ARGS:
    curr_input: the input we want to feed in (IF THERE ARE MORE THAN ONE
                INPUT, THIS CAN BE A LIST.)
    prompt_lib_file: the path to the prompt file.
    prompt_template_str: the prompt template string.
  RETURNS:
    a str prompt that will be sent to OpenAI's GPT server.
  """
  if isinstance(curr_input, str):
    curr_input = [curr_input]
  curr_input = [str(i) for i in curr_input]

  if prompt_lib_file:
    with open(prompt_lib_file, "r") as f:
      prompt = f.read()
  elif prompt_template_str:
    prompt = prompt_template_str
  else:
    raise ValueError("Either prompt_lib_file or prompt_template_str must be provided.")

  for count, i in enumerate(curr_input):
    prompt = prompt.replace(f"!<INPUT {count}>!", i)
  if "<commentblockmarker>###</commentblockmarker>" in prompt:
    prompt = prompt.split("<commentblockmarker>###</commentblockmarker>")[1]
  return prompt.strip()


def safe_generate_response(prompt,
                           gpt_parameter,
                           repeat=5,
                           fail_safe_response="error",
                           func_validate=None,
                           func_clean_up=None,
                           verbose=False):
  if verbose:
    print("--- safe_generate_response() ---")
    print("prompt:", prompt, flush=True)

  if func_validate and func_clean_up:
    for i in range(repeat):
      print("Attempt", i + 1, flush=True)
      curr_gpt_response = GPT_request(prompt, gpt_parameter)

      try:
        if func_validate(curr_gpt_response, prompt=prompt):
          return func_clean_up(curr_gpt_response, prompt=prompt)
        else:
          print("Error: Response validation failed. Response:")
          print(curr_gpt_response, flush=True)
      except Exception as e:
        print("Could not process response. Error:", e, flush=True)
        traceback.print_exc()

  print("Error: Fail safe triggered.", flush=True)
  return fail_safe_response


def safe_generate_structured_response(
  prompt,
  gpt_parameter,
  response_format,
  repeat=5,
  fail_safe_response="error",
  func_validate=None,
  func_clean_up=None,
  verbose=False
):
  if verbose:
    print("--- safe_generate_structured_response() ---")
    print("prompt:", prompt, flush=True)

  if func_validate and func_clean_up:
    for i in range(repeat):
      print("Attempt", i + 1, flush=True)
      curr_gpt_response = GPT_structured_request(prompt, gpt_parameter, response_format)

      try:
        if not isinstance(curr_gpt_response, str) and func_validate(
          curr_gpt_response,
          prompt=prompt
        ):
          return func_clean_up(curr_gpt_response, prompt=prompt)
        print("Error: Response validation failed. Response:")
        print(curr_gpt_response, flush=True)
      except Exception as e:
        print("Could not process response. Error:", e, flush=True)
        traceback.print_exc()

  print("Error: Fail safe triggered.", flush=True)
  return fail_safe_response


def get_embedding(text, model=openai_config["embeddings"]):
  text = text.replace("\n", " ")
  if not text:
    text = "this is blank"
  response = embeddings_client.embeddings.create(input=[text], model=model)
  cost_logger.update_cost(response=response, input_cost=openai_config["embeddings-costs"]["input"], output_cost=openai_config["embeddings-costs"]["output"])
  return response.data[0].embedding

# def get_embedding(documents):
#   api_url = "http://<instance-ip>:8000/embed"
#   payload = {"documents": documents}
#   response = requests.post(api_url, json=payload)
#   response = response.json()
#   return response


if __name__ == '__main__':
  gpt_parameter = {"engine": openai_config["model"], "max_tokens": 50, 
                   "temperature": 0, "top_p": 1, "stream": False,
                   "frequency_penalty": 0, "presence_penalty": 0, 
                   "stop": ['"']}
  curr_input = ["driving to a friend's house"]
  prompt_lib_file = "prompt_template/v1/test_prompt_July5.txt"
  prompt = generate_prompt(curr_input, prompt_lib_file)

  def __func_validate(gpt_response): 
    if len(gpt_response.strip()) <= 1:
      return False
    if len(gpt_response.strip().split(" ")) > 1: 
      return False
    return True
  def __func_clean_up(gpt_response):
    cleaned_response = gpt_response.strip()
    return cleaned_response

  output = safe_generate_response(prompt, 
                                 gpt_parameter,
                                 5,
                                 "rest",
                                 __func_validate,
                                 __func_clean_up,
                                 True)

  print(output)
