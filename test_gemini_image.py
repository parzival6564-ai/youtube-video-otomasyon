from google import genai
from config.settings import get_gemini_api_key

api_key = get_gemini_api_key()
client = genai.Client(api_key=api_key)

print("Attempting image generation using 'gemini-2.5-flash-image'...")
try:
    response = client.models.generate_content(
        model='gemini-2.5-flash-image',
        contents='A professional photo of a red sports car driving through a futuristic city at night, neon lights, 4k'
    )
    print("Response text length:", len(response.text) if response.text else "None")
    print("Candidates:")
    for candidate in response.candidates:
        for part in candidate.content.parts:
            print("Part type:", type(part))
            if hasattr(part, 'inline_data') and part.inline_data:
                print("Found inline data!")
            elif hasattr(part, 'text') and part.text:
                print("Text part:", part.text[:100])
except Exception as e:
    print("Error:", e)
