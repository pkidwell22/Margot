#!/usr/bin/env python3
"""
Manual testing script for image generation

Usage:
    cd margot-backend
    ./venv/bin/python scripts/test_image_generation.py
"""

import asyncio
import base64
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.image_service import get_image_service, ImageGenerationError


async def test_generate_image():
    """Test basic text-to-image generation"""
    print("\n" + "=" * 60)
    print("TEST 1: Text-to-Image Generation")
    print("=" * 60)

    try:
        service = get_image_service()

        print("\nGenerating image from text prompt...")
        print("Prompt: 'A futuristic AI assistant robot in a modern office, photorealistic'")
        print("Resolution: 2K, Aspect Ratio: 16:9")

        result = await service.generate_image(
            prompt="A futuristic AI assistant robot in a modern office, photorealistic",
            resolution="2K",
            aspect_ratio="16:9",
            num_images=1
        )

        # Save image
        output_path = "generated_image.png"
        with open(output_path, "wb") as f:
            f.write(base64.b64decode(result[0]["image_data"]))

        print(f"\n[SUCCESS] Generated image saved to: {output_path}")
        print(f"   Resolution: {result[0]['resolution']}")
        print(f"   Aspect Ratio: {result[0]['aspect_ratio']}")
        print(f"   MIME Type: {result[0]['mime_type']}")
        print(f"   Estimated Cost: ${result[0]['cost_estimate']}")

        return True

    except ImageGenerationError as e:
        print(f"\n[ERROR] Image generation failed: {e}")
        return False
    except ValueError as e:
        print(f"\n[ERROR] Configuration error: {e}")
        print("Make sure GOOGLE_AI_STUDIO_API_KEY is set in your .env file")
        return False
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        return False


async def test_model_info():
    """Test getting model information"""
    print("\n" + "=" * 60)
    print("TEST 2: Model Information")
    print("=" * 60)

    try:
        service = get_image_service()
        info = await service.get_model_info()

        print(f"\n[SUCCESS] Model Info Retrieved")
        print(f"   Model: {info['model']}")
        print(f"   Provider: {info['provider']}")
        print(f"   Capabilities: {', '.join(info['capabilities'])}")
        print(f"   Max Reference Images: {info['max_reference_images']}")
        print(f"   Supported Resolutions: {', '.join(info['supported_resolutions'])}")
        print(f"   Supported Aspect Ratios: {', '.join(info['supported_aspect_ratios'])}")
        print(f"   Pricing:")
        for res, price in info['pricing'].items():
            print(f"      - {res}: {price}")

        return True

    except Exception as e:
        print(f"\n[ERROR] Failed to get model info: {e}")
        return False


async def test_validation():
    """Test input validation"""
    print("\n" + "=" * 60)
    print("TEST 3: Input Validation")
    print("=" * 60)

    try:
        service = get_image_service()

        # Test invalid resolution
        print("\nTesting invalid resolution (8K)...")
        try:
            await service.generate_image(prompt="Test", resolution="8K")
            print("   [FAIL] Should have raised ValueError")
            return False
        except ValueError as e:
            print(f"   [PASS] Correctly rejected: {e}")

        # Test invalid aspect ratio
        print("\nTesting invalid aspect ratio (21:9)...")
        try:
            await service.generate_image(prompt="Test", aspect_ratio="21:9")
            print("   [FAIL] Should have raised ValueError")
            return False
        except ValueError as e:
            print(f"   [PASS] Correctly rejected: {e}")

        # Test invalid num_images
        print("\nTesting invalid num_images (5)...")
        try:
            await service.generate_image(prompt="Test", num_images=5)
            print("   [FAIL] Should have raised ValueError")
            return False
        except ValueError as e:
            print(f"   [PASS] Correctly rejected: {e}")

        print("\n[SUCCESS] All validation tests passed")
        return True

    except Exception as e:
        print(f"\n[ERROR] Validation test failed: {e}")
        return False


async def main():
    """Run all tests"""
    print("\n" + "#" * 60)
    print("# IMAGE GENERATION SERVICE - MANUAL TESTS")
    print("#" * 60)

    results = []

    # Run tests
    results.append(("Model Info", await test_model_info()))
    results.append(("Validation", await test_validation()))

    # Only run image generation if we want to spend money
    print("\n" + "-" * 60)
    response = input("Run image generation test? (costs ~$0.14) [y/N]: ")
    if response.lower() == 'y':
        results.append(("Image Generation", await test_generate_image()))
    else:
        print("Skipping image generation test")

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = 0
    failed = 0
    for name, result in results:
        status = "[PASS]" if result else "[FAIL]"
        print(f"   {status} {name}")
        if result:
            passed += 1
        else:
            failed += 1

    print(f"\nTotal: {passed} passed, {failed} failed")

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
