"""Localized message templates and language-mapping helpers for WhatsApp numbered menus."""

from __future__ import annotations

SUPPORTED_LANGS = ("en", "hi", "kn", "ml", "ta")

LANGUAGE_PROMPT = (
    "🌊 Welcome to *Matsya Coastal Safety*!\n"
    "Please choose your language (reply 1-5):\n\n"
    "1. English\n"
    "2. हिंदी (Hindi)\n"
    "3. ಕನ್ನಡ (Kannada)\n"
    "4. മലയാളം (Malayalam)\n"
    "5. தமிழ் (Tamil)"
)

_LANG_MAP: dict[str, str] = {
    "1": "en",
    "en": "en",
    "eng": "en",
    "english": "en",
    "2": "hi",
    "hi": "hi",
    "hin": "hi",
    "hindi": "hi",
    "हिंदी": "hi",
    "हिन्दी": "hi",
    "3": "kn",
    "kn": "kn",
    "kan": "kn",
    "kannada": "kn",
    "ಕನ್ನಡ": "kn",
    "4": "ml",
    "ml": "ml",
    "mal": "ml",
    "malayalam": "ml",
    "മലയാളം": "ml",
    "5": "ta",
    "ta": "ta",
    "tam": "ta",
    "tamil": "ta",
    "தமிழ்": "ta",
}


def parse_language_choice(raw: str | None) -> str | None:
    """Resolve user input like '1'..'5' or language name/code to an ISO 639-1 code."""
    if not raw:
        return None
    cleaned = raw.strip().casefold().strip(".,!?*")
    return _LANG_MAP.get(cleaned)


_MAIN_MENU: dict[str, str] = {
    "en": (
        "⚓ *Matsya Coastal Safety — Main Menu*\n"
        "Reply with a number (1-6):\n\n"
        "1. 🌊 Sea Weather & Harbour Status\n"
        "2. 🧭 Border Check & Safe Harbour Route\n"
        "3. 🤖 Ask Matsya AI (Safety, Zones & Fishing Info)\n"
        "4. 🚨 Emergency SOS Alert\n"
        "5. 🌐 Change Language\n"
        "6. 🐟 Fish Aggregation Zones (PFZ)\n\n"
        "_Reply 0 anytime to return to this menu._"
    ),
    "hi": (
        "⚓ *मत्स्य तटीय सुरक्षा — मुख्य मेनू*\n"
        "कृपया एक नंबर चुनें (1-6):\n\n"
        "1. 🌊 समुद्र मौसम और बंदरगाह स्थिति\n"
        "2. 🧭 समुद्री सीमा जांच और सुरक्षित बंदरगाह मार्ग\n"
        "3. 🤖 मत्स्य AI से पूछें (सुरक्षा, ज़ोन और मछली जानकारी)\n"
        "4. 🚨 आपातकालीन SOS अलर्ट\n"
        "5. 🌐 भाषा बदलें\n"
        "6. 🐟 मछली संभावित क्षेत्र (PFZ / FAD)\n\n"
        "_किसी भी समय मुख्य मेनू के लिए 0 भेजें।_"
    ),
    "kn": (
        "⚓ *ಮತ್ಸ್ಯ ಕರಾವಳಿ ಸುರಕ್ಷತೆ — ಮುಖ್ಯ ಮೆನು*\n"
        "ದಯವಿಟ್ಟು ಸಂಖ್ಯೆಯನ್ನು ಕಳುಹಿಸಿ (1-6):\n\n"
        "1. 🌊 ಸಮುದ್ರ ಹವಾಮಾನ ಮತ್ತು ಬಂದರು ಸ್ಥಿತಿ\n"
        "2. 🧭 ಗಡಿ ಪರಿಶೀಲನೆ ಮತ್ತು ಸುರಕ್ಷಿತ ಬಂದರು ಮಾರ್ಗ\n"
        "3. 🤖 ಮತ್ಸ್ಯ AI ಕೇಳಿ (ಸುರಕ್ಷತೆ, ವಲಯ ಮತ್ತು ಮೀನುಗಾರಿಕೆ ಮಾಹಿತಿ)\n"
        "4. 🚨 ತುರ್ತು SOS ಎಚ್ಚರಿಕೆ\n"
        "5. 🌐 ಭಾಷೆ ಬದಲಾಯಿಸಿ\n"
        "6. 🐟 ಮೀನು ಲಭ್ಯತೆ ವಲಯಗಳು (PFZ / FAD)\n\n"
        "_ಯಾವಾಗಲಾದರೂ ಮುಖ್ಯ ಮೆನುಗೆ ಹಿಂತಿರುಗಲು 0 ಕಳುಹಿಸಿ._"
    ),
    "ml": (
        "⚓ *മത്സ്യ തീരദേശ സുരക്ഷ — പ്രധാന മെനു*\n"
        "ദയവായി ഒരു നമ്പർ അയക്കുക (1-6):\n\n"
        "1. 🌊 കടൽ കാലാവസ്ഥയും തുറമുഖ നിലയും\n"
        "2. 🧭 അതിർത്തി പരിശോധനയും സുരക്ഷിത തുറമുഖ വഴിയും\n"
        "3. 🤖 മത്സ്യ AI ചോദിക്കൂ (സുരക്ഷ, മേഖലകൾ, മത്സ്യബന്ധന വിവരം)\n"
        "4. 🚨 അടിയന്തര SOS മുന്നറിയിപ്പ്\n"
        "5. 🌐 ഭാഷ മാറ്റുക\n"
        "6. 🐟 മത്സ്യ ലഭ്യതാ മേഖലകൾ (PFZ / FAD)\n\n"
        "_എപ്പോൾ വേണമെങ്കിലും പ്രധാന മെനുവിലേക്ക് മടങ്ങാൻ 0 അയക്കുക._"
    ),
    "ta": (
        "⚓ *மத்ஸ்யா கடலோர பாதுகாப்பு — முதன்மை மெனு*\n"
        "தயவுசெய்து ஒரு எண்ணை அனுப்பவும் (1-6):\n\n"
        "1. 🌊 கடல் வானிலை & துறைமுக நிலை\n"
        "2. 🧭 எல்லை சரிபார்ப்பு & பாதுகாப்பான துறைமுக வழி\n"
        "3. 🤖 மத்ஸ்யா AI கேளுங்கள் (பாதுகாப்பு, மண்டலங்கள் & மீன்பிடி தகவல்)\n"
        "4. 🚨 அவசர SOS எச்சரிக்கை\n"
        "5. 🌐 மொழி மாற்றவும்\n"
        "6. 🐟 மீன் செறிவு மண்டலங்கள் (PFZ / FAD)\n\n"
        "_எப்போதும் முதன்மை மெனுவுக்குத் திரும்ப 0 அனுப்பவும்._"
    ),
}

_PHRASES: dict[str, dict[str, str]] = {
    "invalid_language": {
        "en": "Please reply with 1 to 5 to pick your language.\n\n" + LANGUAGE_PROMPT,
        "hi": "कृपया भाषा चुनने के लिए 1 से 5 तक उत्तर दें।\n\n" + LANGUAGE_PROMPT,
        "kn": "ದಯವಿಟ್ಟು ಭಾಷೆ ಆಯ್ಕೆ ಮಾಡಲು 1 ರಿಂದ 5 ರವರೆಗೆ ಕಳುಹಿಸಿ.\n\n" + LANGUAGE_PROMPT,
        "ml": "ഭാഷ തിരഞ്ഞെടുക്കാൻ ദയവായി 1 മുതൽ 5 വരെ അയക്കുക.\n\n" + LANGUAGE_PROMPT,
        "ta": "மொழியைத் தேர்ந்தெடுக்க 1 முதல் 5 வரை அனுப்பவும்.\n\n" + LANGUAGE_PROMPT,
    },
    "invalid_menu": {
        "en": "❓ Invalid option. Please reply with 1-6 (or 0 for Menu).",
        "hi": "❓ अमान्य विकल्प। कृपया 1-6 (या मेनू के लिए 0) भेजें।",
        "kn": "❓ ತಪ್ಪಾದ ಆಯ್ಕೆ. ದಯವಿಟ್ಟು 1-6 ಕಳುಹಿಸಿ (ಅಥವಾ ಮೆನುಗೆ 0).",
        "ml": "❓ തെറ്റായ തിരഞ്ഞെടുപ്പ്. ദയവായി 1-6 അയക്കുക (മെനുവിന് 0).",
        "ta": "❓ தவறான தேர்வு. 1-6 அனுப்பவும் (மெனுவுக்கு 0).",
    },
    "pick_harbour": {
        "en": "🌊 *Select a Harbour / Landing Site* (reply with number, or 0 for Menu):",
        "hi": "🌊 *बंदरगाह चुनें* (नंबर भेजें, या मेनू के लिए 0):",
        "kn": "🌊 *ಬಂದರು / ಇಳಿದಾಣ ಆಯ್ಕೆಮಾಡಿ* (ಸಂಖ್ಯೆ ಕಳುಹಿಸಿ, ಅಥವಾ ಮೆನುಗೆ 0):",
        "ml": "🌊 *തുറമുഖം തിരഞ്ഞെടുക്കുക* (നമ്പർ അയക്കുക, മെനുവിന് 0):",
        "ta": "🌊 *துறைமுகத்தைத் தேர்ந்தெடுக்கவும்* (எண்ணை அனுப்பவும், மெனுவுக்கு 0):",
    },
    "invalid_harbour": {
        "en": "Please reply with a valid harbour number from the list, or 0 for Menu.",
        "hi": "कृपया सूची से सही बंदरगाह नंबर भेजें, या मेनू के लिए 0।",
        "kn": "ದಯವಿಟ್ಟು ಪಟ್ಟಿಯಿಂದ ಸರಿಯಾದ ಬಂದರು ಸಂಖ್ಯೆ ಕಳುಹಿಸಿ, ಅಥವಾ ಮೆನುಗೆ 0.",
        "ml": "ദയവായി പട്ടികയിലെ ശരിയായ തുറമുഖ നമ്പർ അയക്കുക, അല്ലെങ്കിൽ മെനുവിന് 0.",
        "ta": "பட்டியலில் உள்ள சரியான துறைமுக எண்ணை அனுப்பவும், அல்லது மெனுவுக்கு 0.",
    },
    "ask_location": {
        "en": (
            "🧭 *Border Check & Safe Harbour Route*\n"
            "Tap *+* -> *Location* -> *Send Current Location* on WhatsApp,\n"
            "OR type coordinates like `12.85, 74.83`.\n\n"
            "_Reply 0 for Main Menu._"
        ),
        "hi": (
            "🧭 *समुद्री सीमा जांच और सुरक्षित बंदरगाह मार्ग*\n"
            "WhatsApp पर *+* -> *Location* भेजें,\n"
            "या निर्देशांक टाइप करें जैसे `12.85, 74.83`।\n\n"
            "_मुख्य मेनू के लिए 0 भेजें।_"
        ),
        "kn": (
            "🧭 *ಗಡಿ ಪರಿಶೀಲನೆ ಮತ್ತು ಸುರಕ್ಷಿತ ಬಂದರು ಮಾರ್ಗ*\n"
            "WhatsApp ನಲ್ಲಿ *+* -> *Location* ಕಳುಹಿಸಿ,\n"
            "ಅಥವಾ ಅಕ್ಷಾಂಶ/ರೇಖಾಂಶ ಟೈಪ್ ಮಾಡಿ ಉದಾ: `12.85, 74.83`.\n\n"
            "_ಮುಖ್ಯ ಮೆನುಗೆ 0 ಕಳುಹಿಸಿ._"
        ),
        "ml": (
            "🧭 *അതിർത്തി പരിശോധനയും സുരക്ഷിത തുറമുഖ വഴിയും*\n"
            "WhatsApp-ൽ *+* -> *Location* അയക്കുക,\n"
            "അല്ലെങ്കിൽ നിർദ്ദേശാങ്കങ്ങൾ ടൈപ്പ് ചെയ്യുക ഉദാ: `12.85, 74.83`.\n\n"
            "_പ്രധാന മെനുവിന് 0 അയക്കുക._"
        ),
        "ta": (
            "🧭 *எல்லை சரிபார்ப்பு & பாதுகாப்பான துறைமுக வழி*\n"
            "WhatsApp-ல் *+* -> *Location* அனுப்பவும்,\n"
            "அல்லது ஆயத்தொலைவுகளைத் தட்டச்சு செய்யவும் எ.கா: `12.85, 74.83`.\n\n"
            "_முதன்மை மெனுவுக்கு 0 அனுப்பவும்._"
        ),
    },
    "invalid_location": {
        "en": "📍 Could not read coordinates. Send a WhatsApp Location pin or type `lat, lon` (e.g. `12.85, 74.83`), or 0 for Menu.",
        "hi": "📍 स्थान नहीं मिला। WhatsApp Location पिन भेजें या `12.85, 74.83` लिखें, या मेनू के लिए 0।",
        "kn": "📍 ಸ್ಥಳ ತಿಳಿಯಲಿಲ್ಲ. WhatsApp Location ಕಳುಹಿಸಿ ಅಥವಾ `12.85, 74.83` ಎಂದು ಟೈಪ್ ಮಾಡಿ, ಅಥವಾ ಮೆನುಗೆ 0.",
        "ml": "📍 സ്ഥാനം ലഭിച്ചില്ല. WhatsApp Location പിൻ അയക്കുക അല്ലെങ്കിൽ `12.85, 74.83` ടൈപ്പ് ചെയ്യുക, മെനുവിന് 0.",
        "ta": "📍 இடம் புரியவில்லை. WhatsApp Location அனுப்பவும் அல்லது `12.85, 74.83` என தட்டச்சு செய்யவும், மெனுவுக்கு 0.",
    },
    "ask_ai": {
        "en": (
            "🤖 *Matsya AI Guide*\n"
            "Ask any question about sea safety, weather alerts, restricted zones, tides, or fishing rules.\n\n"
            "_Reply 0 anytime for Main Menu._"
        ),
        "hi": (
            "🤖 *मत्स्य AI गाइड*\n"
            "समुद्री सुरक्षा, मौसम अलर्ट, प्रतिबंधित क्षेत्र या मछली पकड़ने के नियमों के बारे में कोई भी सवाल पूछें।\n\n"
            "_मुख्य मेनू के लिए 0 भेजें।_"
        ),
        "kn": (
            "🤖 *ಮತ್ಸ್ಯ AI ಮಾರ್ಗದರ್ಶಿ*\n"
            "ಸಮುದ್ರ ಸುರಕ್ಷತೆ, ಹವಾಮಾನ ಎಚ್ಚರಿಕೆ, ನಿರ್ಬಂಧಿತ ವಲಯ ಅಥವಾ ಮೀನುಗಾರಿಕೆ ನಿಯಮಗಳ ಬಗ್ಗೆ ಕೇಳಿ.\n\n"
            "_ಮುಖ್ಯ ಮೆನುಗೆ 0 ಕಳುಹಿಸಿ._"
        ),
        "ml": (
            "🤖 *മത്സ്യ AI സഹായി*\n"
            "കടൽ സുരക്ഷ, കാലാവസ്ഥ മുന്നറിയിപ്പുകൾ, നിരോധിത മേഖലകൾ, മത്സ്യബന്ധന നിയമങ്ങൾ എന്നിവ ചോദിക്കാം.\n\n"
            "_പ്രധാന മെനുവിന് 0 അയക്കുക._"
        ),
        "ta": (
            "🤖 *மத்ஸ்யா AI வழிகாட்டி*\n"
            "கடல் பாதுகாப்பு, வானிலை எச்சரிக்கை, தடை செய்யப்பட்ட பகுதிகள் அல்லது மீன்பிடி விதிகள் பற்றி கேளுங்கள்.\n\n"
            "_முதன்மை மெனுவுக்கு 0 அனுப்பவும்._"
        ),
    },
    "sos_confirm": {
        "en": (
            "🚨 *EMERGENCY SOS CONFIRMATION*\n"
            "Reply *YES* or send your WhatsApp *Location* pin to broadcast an SOS alert and notify your emergency contacts.\n"
            "📞 Indian Coast Guard: *1554* | Emergency: *112*\n\n"
            "_Reply 0 to go back._"
        ),
        "hi": (
            "🚨 *आपातकालीन SOS पुष्टि*\n"
            "SOS अलर्ट भेजने और अपने आपातकालीन संपर्कों को सूचित करने के लिए *YES* लिखें या *Location* भेजें।\n"
            "📞 भारतीय तटरक्षक: *1554* | आपातकालीन: *112*\n\n"
            "_वापस जाने के लिए 0 भेजें।_"
        ),
        "kn": (
            "🚨 *ತುರ್ತು SOS ದೃಢೀಕರಣ*\n"
            "SOS ಎಚ್ಚರಿಕೆ ಕಳುಹಿಸಲು ಮತ್ತು ತುರ್ತು ಸಂಪರ್ಕಗಳಿಗೆ ತಿಳಿಸಲು *YES* ಎಂದು ಕಳುಹಿಸಿ ಅಥವಾ *Location* ಹಂಚಿಕೊಳ್ಳಿ.\n"
            "📞 ಭಾರತೀಯ ಕರಾವಳಿ ರಕ್ಷಣಾ ಪಡೆ: *1554* | ತುರ್ತು: *112*\n\n"
            "_ಹಿಂದಕ್ಕೆ ಹೋಗಲು 0 ಕಳುಹಿಸಿ._"
        ),
        "ml": (
            "🚨 *അടിയന്തര SOS സ്ഥിരീകരണം*\n"
            "SOS മുന്നറിയിപ്പ് അയക്കാൻ *YES* എന്ന് മറുപടി നൽകുക അല്ലെങ്കിൽ *Location* അയക്കുക.\n"
            "📞 ഇന്ത്യൻ കോസ്റ്റ് ഗാർഡ്: *1554* | അടിയന്തരം: *112*\n\n"
            "_തിരികെ പോകാൻ 0 അയക്കുക._"
        ),
        "ta": (
            "🚨 *அவசர SOS உறுதிப்படுத்தல்*\n"
            "SOS எச்சரிக்கை அனுப்ப *YES* என அனுப்பவும் அல்லது *Location* பகிரவும்.\n"
            "📞 இந்திய கடலோர காவல்படை: *1554* | அவசர எண்: *112*\n\n"
            "_திரும்பிச் செல்ல 0 அனுப்பவும்._"
        ),
    },
    "sos_active": {
        "en": "🚨 *SOS is active.* Send your WhatsApp *Location* pin to share your position.",
        "hi": "🚨 *SOS सक्रिय है।* अपनी स्थिति बताने के लिए WhatsApp *Location* पिन भेजें।",
        "kn": "🚨 *SOS ಸಕ್ರಿಯವಾಗಿದೆ.* ನಿಮ್ಮ ಸ್ಥಳ ತಿಳಿಸಲು WhatsApp *Location* ಪಿನ್ ಕಳುಹಿಸಿ.",
        "ml": "🚨 *SOS സജീവമാണ്.* സ്ഥാനം അറിയിക്കാൻ WhatsApp *Location* പിൻ അയക്കുക.",
        "ta": "🚨 *SOS செயலில் உள்ளது.* உங்கள் இடத்தைப் பகிர WhatsApp *Location* பின் அனுப்பவும்.",
    },
    "sos_sent": {
        "en": "🚨 *SOS alert sent to {count} emergency contact(s).* Delivery is not confirmed.",
        "hi": "🚨 *SOS अलर्ट {count} आपातकालीन संपर्क को भेजा गया।* पहुँचने की पुष्टि नहीं है।",
        "kn": "🚨 *SOS ಎಚ್ಚರಿಕೆಯನ್ನು {count} ತುರ್ತು ಸಂಪರ್ಕಕ್ಕೆ ಕಳುಹಿಸಲಾಗಿದೆ.* ತಲುಪಿದ್ದು ಖಚಿತವಾಗಿಲ್ಲ.",
        "ml": "🚨 *SOS അലേർട്ട് {count} അടിയന്തര കോൺടാക്റ്റിന് അയച്ചു.* ലഭിച്ചെന്ന് ഉറപ്പില്ല.",
        "ta": "🚨 *SOS எச்சரிக்கை {count} அவசர தொடர்புக்கு அனுப்பப்பட்டது.* சென்றடைந்தது உறுதியாகவில்லை.",
    },
    "sos_not_sent": {
        "en": "⛔ *SOS saved, but your contacts were NOT alerted.*",
        "hi": "⛔ *SOS दर्ज हुआ, पर आपके संपर्कों को अलर्ट नहीं भेजा जा सका।*",
        "kn": "⛔ *SOS ದಾಖಲಾಗಿದೆ, ಆದರೆ ನಿಮ್ಮ ಸಂಪರ್ಕಗಳಿಗೆ ಎಚ್ಚರಿಕೆ ಹೋಗಿಲ್ಲ.*",
        "ml": "⛔ *SOS രേഖപ്പെടുത്തി, പക്ഷേ നിങ്ങളുടെ കോൺടാക്റ്റുകൾക്ക് അലേർട്ട് പോയില്ല.*",
        "ta": "⛔ *SOS பதிவானது, ஆனால் உங்கள் தொடர்புகளுக்கு எச்சரிக்கை செல்லவில்லை.*",
    },
    "sos_call_now": {
        "en": (
            "📞 Call Indian Coast Guard *1554* or *112* now.\n"
            "⚠️ SOS needs cellular coverage; NOT a replacement for VHF/EPIRB.\n\n"
            "Reply *CANCEL* to mark as false alarm, or *0* for Main Menu."
        ),
        "hi": (
            "📞 अभी तटरक्षक *1554* या *112* पर कॉल करें।\n"
            "⚠️ SOS के लिए नेटवर्क ज़रूरी है; यह VHF/EPIRB का विकल्प नहीं है।\n\n"
            "गलत अलार्म हो तो *CANCEL* भेजें, या मेनू के लिए *0*।"
        ),
        "kn": (
            "📞 ಈಗಲೇ ಕರಾವಳಿ ಕಾವಲು ಪಡೆ *1554* ಅಥವಾ *112* ಕ್ಕೆ ಕರೆ ಮಾಡಿ.\n"
            "⚠️ SOS ಗೆ ನೆಟ್‌ವರ್ಕ್ ಅಗತ್ಯ; ಇದು VHF/EPIRB ಗೆ ಬದಲಿಯಲ್ಲ.\n\n"
            "ತಪ್ಪು ಎಚ್ಚರಿಕೆಯಾದರೆ *CANCEL* ಕಳುಹಿಸಿ, ಅಥವಾ ಮೆನುಗೆ *0*."
        ),
        "ml": (
            "📞 ഇപ്പോൾ തന്നെ കോസ്റ്റ് ഗാർഡ് *1554* അല്ലെങ്കിൽ *112*-ൽ വിളിക്കുക.\n"
            "⚠️ SOS-ന് നെറ്റ്‌വർക്ക് വേണം; VHF/EPIRB-ന് പകരമല്ല.\n\n"
            "തെറ്റായ അലാറമെങ്കിൽ *CANCEL* അയക്കുക, അല്ലെങ്കിൽ മെനുവിന് *0*."
        ),
        "ta": (
            "📞 இப்போதே கடலோர காவல்படை *1554* அல்லது *112*-ஐ அழைக்கவும்.\n"
            "⚠️ SOS-க்கு நெட்வொர்க் தேவை; VHF/EPIRB-க்கு மாற்று அல்ல.\n\n"
            "தவறான எச்சரிக்கை என்றால் *CANCEL* அனுப்பவும், அல்லது மெனுவுக்கு *0*."
        ),
    },
    "sos_no_location": {
        "en": "📍 Location unknown. Send your WhatsApp *Location pin* to share it.",
        "hi": "📍 स्थान अज्ञात है। अपना WhatsApp *Location pin* भेजें।",
        "kn": "📍 ಸ್ಥಳ ತಿಳಿದಿಲ್ಲ. ನಿಮ್ಮ WhatsApp *Location pin* ಕಳುಹಿಸಿ.",
        "ml": "📍 സ്ഥാനം അറിയില്ല. നിങ്ങളുടെ WhatsApp *Location pin* അയക്കുക.",
        "ta": "📍 இடம் தெரியவில்லை. உங்கள் WhatsApp *Location pin* அனுப்பவும்.",
    },
    "sos_cancel_not_sent": {
        "en": "⚠️ Some contacts could NOT be told about the cancellation. Please call them.",
        "hi": "⚠️ कुछ संपर्कों को रद्द होने की सूचना नहीं मिली। कृपया उन्हें कॉल करें।",
        "kn": "⚠️ ಕೆಲವು ಸಂಪರ್ಕಗಳಿಗೆ ರದ್ದತಿ ಮಾಹಿತಿ ಹೋಗಿಲ್ಲ. ದಯವಿಟ್ಟು ಅವರಿಗೆ ಕರೆ ಮಾಡಿ.",
        "ml": "⚠️ ചില കോൺടാക്റ്റുകളെ റദ്ദാക്കിയത് അറിയിക്കാനായില്ല. ദയവായി അവരെ വിളിക്കുക.",
        "ta": "⚠️ சில தொடர்புகளுக்கு ரத்து தகவல் செல்லவில்லை. அவர்களை அழைக்கவும்.",
    },
    "sos_cancelled": {
        "en": "✅ Your active SOS alert has been cancelled.\n\n_Reply 0 for Main Menu._",
        "hi": "✅ आपका सक्रिय SOS अलर्ट रद्द कर दिया गया है।\n\n_मुख्य मेनू के लिए 0 भेजें।_",
        "kn": "✅ ನಿಮ್ಮ ಸಕ್ರಿಯ SOS ಎಚ್ಚರಿಕೆಯನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ.\n\n_ಮುಖ್ಯ ಮೆನುಗೆ 0 ಕಳುಹಿಸಿ._",
        "ml": "✅ നിങ്ങളുടെ സജീവ SOS മുന്നറിയിപ്പ് റദ്ദാക്കി.\n\n_പ്രധാന മെനുവിന് 0 അയക്കുക._",
        "ta": "✅ உங்கள் செயலில் உள்ள SOS எச்சரிக்கை ரத்து செய்யப்பட்டது.\n\n_முதன்மை மெனுவுக்கு 0 அனுப்பவும்._",
    },
    "guidance_disclaimer": {
        "en": "⚠️ Guidance only, not navigation. Follow INCOIS/Coast Guard warnings (1554).",
        "hi": "⚠️ केवल मार्गदर्शन, नेविगेशन नहीं। INCOIS/तटरक्षक (1554) चेतावनियों का पालन करें।",
        "kn": "⚠️ ಮಾರ್ಗದರ್ಶನ ಮಾತ್ರ, ನೌಕಾಯಾನವಲ್ಲ. INCOIS/ಕರಾವಳಿ ರಕ್ಷಣಾ (1554) ಎಚ್ಚರಿಕೆ ಅನುಸರಿಸಿ.",
        "ml": "⚠️ മാർഗ്ഗനിർദ്ദേശം മാത്രം, നാവിഗേഷനല്ല. INCOIS/കോസ്റ്റ് ഗാർഡ് (1554) നിർദ്ദേശം പാലിക്കുക.",
        "ta": "⚠️ வழிகாட்டுதல் மட்டுமே, வழிசெலுத்தல் அல்ல. INCOIS/கடலோர காவல்படை (1554) எச்சரிக்கையைப் பின்பற்றவும்.",
    },
    "ask_fishing_zone": {
        "en": "🐟 *Fish Aggregation Zones (PFZ / FAD)*\nShare your WhatsApp *Location Pin* or reply with a harbour number below:",
        "hi": "🐟 *मत्स्य संभावित क्षेत्र (PFZ / FAD)*\nअपना WhatsApp *Location* भेजें या नीचे दिए बंदरगाह का नंबर चुनें:",
        "kn": "🐟 *ಮೀನು ಲಭ್ಯತೆ ವಲಯಗಳು (PFZ / FAD)*\nನಿಮ್ಮ WhatsApp *Location* ಕಳುಹಿಸಿ ಅಥವಾ ಕೆಳಗಿನ ಬಂದರು ಸಂಖ್ಯೆ ಆಯ್ಕೆಮಾಡಿ:",
        "ml": "🐟 *മത്സ്യ ലഭ്യതാ മേഖലകൾ (PFZ / FAD)*\nനിങ്ങളുടെ WhatsApp *Location* അയക്കുക അല്ലെങ്കിൽ താഴെ ഒരു തുറമുഖ നമ്പർ നൽകുക:",
        "ta": "🐟 *மீன் செறிவு மண்டலங்கள் (PFZ / FAD)*\nஉங்கள் WhatsApp *Location* பகிரவும் அல்லது கீழே உள்ள துறைமுக எண்ணை அனுப்பவும்:",
    },
    "no_fishing_zones": {
        "en": "🐟 No active fish aggregation zones found within 60 km right now. Reply 0 for Main Menu.",
        "hi": "🐟 60 किमी के भीतर कोई सक्रिय मत्स्य क्षेत्र नहीं मिला। मेनू के लिए 0 भेजें।",
        "kn": "🐟 60 ಕಿಮೀ ವ್ಯಾಪ್ತಿಯಲ್ಲಿ ಸದ್ಯ ಯಾವುದೇ ಮೀನು ವಲಯಗಳು ಕಂಡುಬಂದಿಲ್ಲ. ಮೆನುಗೆ 0 ಕಳುಹಿಸಿ.",
        "ml": "🐟 60 കി.മീ ചുറ്റളവിൽ സജീവ മത്സ്യ മേഖലകളൊന്നും ലഭ്യമല്ല. മെനുവിന് 0 അയക്കുക.",
        "ta": "🐟 60 கி.மீ சுற்றளவில் தற்போது மீன் மண்டலங்கள் எதுவும் இல்லை. மெனுவுக்கு 0 அனுப்பவும்.",
    },
    "service_error": {
        "en": "⚠️ Service temporarily unavailable. Reply 0 for Main Menu or call 1554 for emergencies.",
        "hi": "⚠️ सेवा अस्थायी रूप से अनुपलब्ध है। मेनू के लिए 0 भेजें या आपातकाल में 1554 पर कॉल करें।",
        "kn": "⚠️ ಸೇವೆ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ. ಮೆನುಗೆ 0 ಕಳುಹಿಸಿ ಅಥವಾ ತುರ್ತುಗೆ 1554 ಕರೆ ಮಾಡಿ.",
        "ml": "⚠️ സേവനം താൽക്കാലികമായി ലഭ്യമല്ല. മെനുവിന് 0 അയക്കുക അല്ലെങ്കിൽ 1554 വിളിക്കുക.",
        "ta": "⚠️ சேவை தற்காலிகமாக இல்லை. மெனுவுக்கு 0 அனுப்பவும் அல்லது அவசரத்திற்கு 1554 அழைக்கவும்.",
    },
}


def get_main_menu_text(lang: str) -> str:
    """Return the localized 6-option Matsya Main Menu."""
    return _MAIN_MENU.get(lang, _MAIN_MENU["en"])


def get_phrase(key: str, lang: str) -> str:
    """Return localized menu prompt/error text with English fallback."""
    bucket = _PHRASES.get(key, {})
    return bucket.get(lang) or bucket.get("en", "")


def format_sos_reply(*, notified: int, lat: float | None, lon: float | None, lang: str) -> str:
    """Reply after an SOS send: say how many contacts it went to, or that nobody was alerted."""
    headline = (
        get_phrase("sos_sent", lang).format(count=notified)
        if notified > 0
        else get_phrase("sos_not_sent", lang)
    )
    where = (
        get_phrase("sos_no_location", lang)
        if lat is None or lon is None
        else f"📍 `{lat:.4f}, {lon:.4f}`"
    )
    return f"{headline}\n{where}\n{get_phrase('sos_call_now', lang)}"
