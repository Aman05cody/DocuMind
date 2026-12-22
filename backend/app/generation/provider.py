"""Opt-in Groq structured-output provider. No key, no request."""
import os
import time
import httpx

DEFAULT_MODEL="openai/gpt-oss-20b"
URL="https://api.groq.com/openai/v1/chat/completions"
def object_schema(properties):
    return {"type":"object","additionalProperties":False,"required":list(properties),"properties":properties}

EVIDENCE=object_schema({"source_id":{"type":"string"},"quote":{"type":"string"}})
CLAIM=object_schema({"text":{"type":"string"},"evidence":{"type":"array","items":EVIDENCE}})
SCHEMA=object_schema({"status":{"type":"string","enum":["answered","insufficient_evidence"]},
                      "claims":{"type":"array","items":CLAIM}})

class ProviderError(RuntimeError):
    pass

class GroqProvider:
    def __init__(self, key=None, model=DEFAULT_MODEL, *, transport=None, sleep=time.sleep):
        self.key=key or os.environ.get("GROQ_API_KEY")
        if not self.key:raise ProviderError("Groq key not configured")
        self.model=model
        self.transport=transport
        self.sleep=sleep

    def complete(self,messages):
        payload={"model":self.model,"messages":messages,"temperature":0.1,"max_completion_tokens":1000,
                 "stream":False,"response_format":{"type":"json_schema","json_schema":{
                  "name":"documind_answer","strict":True,"schema":SCHEMA}}}
        headers={"Authorization":f"Bearer {self.key}","Content-Type":"application/json"}
        with httpx.Client(timeout=httpx.Timeout(25,connect=5),transport=self.transport,follow_redirects=False,trust_env=False) as client:
            for attempt in range(3):
                try:
                    res=client.post(URL,headers=headers,json=payload)
                except (httpx.TimeoutException,httpx.NetworkError) as exc:
                    if attempt==2:raise ProviderError("Provider unavailable") from None
                    self.sleep(.5*(2**attempt));continue
                except httpx.HTTPError:
                    raise ProviderError("Provider connection failed") from None
                if res.status_code in {429,500,502,503,504}:
                    try: delay=float(res.headers.get("Retry-After",.5*(2**attempt)))
                    except ValueError:delay=1
                    if attempt==2 or delay>5:raise ProviderError("Provider rate limit or temporary failure")
                    self.sleep(max(.1,delay));continue
                if res.status_code!=200:raise ProviderError(f"Provider rejected request (HTTP {res.status_code})")
                try:
                    if len(res.content)>100_000:raise ValueError()
                    outcome=res.json()["choices"][0]
                    if outcome["finish_reason"]!="stop":raise ValueError()
                    content=outcome["message"]["content"]
                    if not isinstance(content,str) or len(content)>15_000:raise ValueError()
                    return content
                except (KeyError,IndexError,TypeError,ValueError):
                    raise ProviderError("Invalid or incomplete provider response") from None
        raise ProviderError("Provider unavailable")
