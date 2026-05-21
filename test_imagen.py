from google import genai
from google.genai import types
from config.settings import get_gemini_api_key

api_key = get_gemini_api_key()
client = genai.Client(api_key=api_key)

print("Attempting image generation using 'imagen-4.0-generate-001'...")
try:
    response = client.models.generate_images(
        model='imagen-4.0-generate-001',
        prompt="A professional photo of a red sports car driving through a futuristic city at night, neon lights, 4k",
        config=types.GenerateImagesConfig(
            number_of_images=1,
            aspect_ratio="9:16",
            output_mime_type="image/jpeg"
        )
    )
    print("Generation response:", response)
    if response.generated_images:
        print("Generated image successfully! Saving...")
        response.generated_images[0].image.save("test_imagen_output.jpg")
        print("Saved to test_imagen_output.jpg")
except Exception as e:
    print("Error generating image:", e)
