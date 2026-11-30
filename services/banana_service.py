"""
services/banana_service.py - Banana Game API Interoperability Service
====================================================================
Demonstrates:
  - Theme B: Interoperability
    * Communicating with the external University of Bedfordshire REST service
    * HTTP GET requests with custom User-Agent, HTTPS/HTTP fallback, and timeouts
    * Parsing dynamic JSON payloads
    * Resilient error handling and verified fallback puzzles for network resilience

API Endpoint: https://marcconrad.com/uob/banana/api.php?out=json
Observed JSON Response structure:
  {
    "question": "https://www.sanfoh.com/uob/banana/data/tb....png",
    "solution": 8
  }
"""

import logging
import random
import requests
import urllib3

# Suppress InsecureRequestWarning if SSL fallback triggers
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)

BANANA_API_URL = "https://marcconrad.com/uob/banana/api.php?out=json"
BANANA_API_HTTP_URL = "http://marcconrad.com/uob/banana/api.php?out=json"
REQUEST_TIMEOUT = 6  # seconds

# Curated, verified fallback puzzles from the University Banana API dataset
# Ensures graceful degradation if the external university server is temporarily unreachable
FALLBACK_PUZZLES = [
    {
        "question": "https://www.sanfoh.com/uob/banana/data/tb0b0edafeccba6a9ac5d8ddc0cn111.png",
        "solution": 1
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/tb30cadfb0ee69c03a41351a651n88.png",
        "solution": 8
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t57fdec91b94ff8c19c7d903807n12.png",
        "solution": 2
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t58beac222e7adb19012264c235n78.png",
        "solution": 8
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t5eaf3b3fe25f6082c904c22d9cn83.png",
        "solution": 3
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t62f974a0b9a0cc353c8bf489aan28.png",
        "solution": 8
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t637f2ed97760ab679fe228a584n26.png",
        "solution": 6
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t64d1fda6c163888c5759dc3b79n99.png",
        "solution": 9
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t69901eca4a6a2ecec71a7b4f02n24.png",
        "solution": 4
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t6b24208d0f64a9b49fce025f32n120.png",
        "solution": 0
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t6b8e208d39a5622cc59113140an59.png",
        "solution": 9
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t6bb5ab0470f5433ab57bc85ed8n39.png",
        "solution": 9
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t6c6141b802f66d52caa1592ef7n89.png",
        "solution": 9
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t70c9af9b2750792cc9835e656cn64.png",
        "solution": 4
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t71d5433e04de68a49764d3e199n114.png",
        "solution": 4
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t72abdd7db00fd692bddc7bc4b2n63.png",
        "solution": 3
    },
    {
        "question": "https://www.sanfoh.com/uob/banana/data/t730a36944511c749ee935bd3bfn73.png",
        "solution": 3
    }
]


class BananaApiService:
    """
    Encapsulates all external communications with the University of Bedfordshire
    Banana Puzzle API.
    """

    @classmethod
    def fetch_puzzle(cls):
        """
        Retrieves a puzzle from the external API with automatic HTTPS/HTTP fallback.
        
        Returns:
            dict: {
                "question": str (image URL),
                "solution": int (target answer),
                "is_fallback": bool
            }
        """
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ChimpLogic-GameEngine/1.0 (University of Bedfordshire Assignment Client)"
        }

        urls_to_try = [BANANA_API_URL, BANANA_API_HTTP_URL]

        for url in urls_to_try:
            try:
                # Theme B: Interoperability - Sending HTTP/HTTPS GET request to external server
                response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)

                if response.status_code == 200:
                    data = response.json()
                    if "question" in data and "solution" in data:
                        question_url = str(data["question"]).strip()
                        # Upgrade HTTP image links to HTTPS to avoid browser mixed-content warnings
                        if question_url.startswith("http://www.sanfoh.com"):
                            question_url = "https://" + question_url[len("http://"):]

                        return {
                            "question": question_url,
                            "solution": int(data["solution"]),
                            "is_fallback": False
                        }
                    logger.warning("Banana API returned unexpected JSON keys: %s", data)
                else:
                    logger.warning("Banana API responded with non-200 status: %d", response.status_code)

            except requests.exceptions.SSLError:
                # If university or proxy environment has strict/self-signed SSL certificates
                try:
                    logger.info("SSL error encountered; retrying with verify=False for %s", url)
                    response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT, verify=False)
                    if response.status_code == 200:
                        data = response.json()
                        if "question" in data and "solution" in data:
                            question_url = str(data["question"]).strip()
                            if question_url.startswith("http://www.sanfoh.com"):
                                question_url = "https://" + question_url[len("http://"):]
                            return {
                                "question": question_url,
                                "solution": int(data["solution"]),
                                "is_fallback": False
                            }
                except Exception as exc:
                    logger.debug("SSL verify=False retry failed: %s", exc)
            except (requests.exceptions.RequestException, ValueError, TypeError) as exc:
                logger.warning("Attempt connecting to Banana API (%s) failed: %s", url, exc)

        # Graceful Fallback: Ensure uninterrupted user experience
        logger.info("Engaging offline fallback puzzle to maintain gameplay integrity.")
        fallback_item = random.choice(FALLBACK_PUZZLES)
        return {
            "question": fallback_item["question"],
            "solution": fallback_item["solution"],
            "is_fallback": True
        }
