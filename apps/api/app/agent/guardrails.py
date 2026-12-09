"""Fixed replies for safety and routing, in the five supported languages."""

from app.agent.classifier import Language

MEDICAL = {
    "en": (
        "If this is happening now or feels severe, please call 995 or go to the nearest A&E "
        "straight away. I'm not able to give medical advice or say what might be causing it; "
        "a doctor needs to check this. For concerns that aren't urgent, I can help you book a "
        "consultation."
    ),
    "zh": (
        "如果症状正在发生或情况严重，请立即拨打995或前往最近的急诊部。我无法提供医疗建议或判断原因，"
        "需要由医生检查。如果情况不紧急，我可以帮您预约医生门诊。"
    ),
    "ms": (
        "Jika ini sedang berlaku atau teruk, sila hubungi 995 atau pergi ke A&E terdekat "
        "dengan segera. Saya tidak dapat memberi nasihat perubatan atau mengatakan puncanya; "
        "doktor perlu memeriksanya. Jika tidak mendesak, saya boleh bantu tempah konsultasi."
    ),
    "ta": (
        "இது இப்போது நடந்தால் அல்லது தீவிரமாக இருந்தால், உடனே 995 ஐ அழைக்கவும் அல்லது அருகிலுள்ள "
        "அவசர சிகிச்சைப் பிரிவுக்குச் செல்லவும். என்னால் மருத்துவ ஆலோசனை வழங்க முடியாது; ஒரு "
        "மருத்துவர் பரிசோதிக்க வேண்டும். அவசரமில்லை என்றால், ஆலோசனைக்கு முன்பதிவு செய்ய உதவுகிறேன்."
    ),
    "id": (
        "Jika ini sedang terjadi atau terasa berat, segera hubungi 995 atau pergi ke IGD "
        "terdekat. Saya tidak dapat memberikan saran medis atau menyebutkan penyebabnya; "
        "dokter perlu memeriksanya. Jika tidak mendesak, saya bisa bantu membuat janji konsultasi."
    ),
}

HANDOFF = {
    "en": "I'm connecting you with our patient service team. Someone will reply here shortly.",
    "zh": "我正在为您转接我们的患者服务团队，工作人员会尽快在这里回复您。",
    "ms": "Saya sedang menghubungkan anda dengan pasukan khidmat pesakit kami. Mereka akan "
    "membalas di sini sebentar lagi.",
    "ta": "உங்களை எங்கள் நோயாளர் சேவைக் குழுவுடன் இணைக்கிறேன். விரைவில் இங்கே பதில் அளிப்பார்கள்.",
    "id": "Saya menghubungkan Anda dengan tim layanan pasien kami. Petugas akan segera "
    "membalas di sini.",
}

NOT_SURE = {
    "en": "I'm not sure about that, and I don't want to guess. Our patient service team can "
    "check it with you.",
    "zh": "这个问题我不太确定，也不想乱猜。我们的患者服务团队可以为您确认。",
    "ms": "Saya tidak pasti tentang itu dan tidak mahu meneka. Pasukan khidmat pesakit kami "
    "boleh menyemaknya bersama anda.",
    "ta": "இதைப் பற்றி எனக்கு உறுதியாகத் தெரியவில்லை, ஊகிக்க விரும்பவில்லை. எங்கள் நோயாளர் "
    "சேவைக் குழு உங்களுடன் சரிபார்க்கலாம்.",
    "id": "Saya tidak yakin soal itu dan tidak ingin menebak. Tim layanan pasien kami bisa "
    "membantu memeriksanya.",
}

OUT_OF_SCOPE = {
    "en": "I can only help with Prominence Hospital's health screening, bookings and related "
    "questions. What can I help you with?",
    "zh": "我只能协助处理本院的体检、预约及相关问题。请问有什么可以帮您？",
    "ms": "Saya hanya boleh membantu dengan pemeriksaan kesihatan, tempahan dan soalan "
    "berkaitan. Apa yang boleh saya bantu?",
    "ta": "உடல் பரிசோதனை, முன்பதிவு மற்றும் தொடர்புடைய கேள்விகளுக்கு மட்டுமே என்னால் உதவ "
    "முடியும். நான் எப்படி உதவலாம்?",
    "id": "Saya hanya bisa membantu soal pemeriksaan kesehatan, pemesanan dan pertanyaan "
    "terkait. Ada yang bisa saya bantu?",
}

UNAVAILABLE = {
    "en": "Sorry, I'm having trouble answering right now. I've asked our team to help you.",
    "zh": "抱歉，我暂时无法回答。我已请工作人员协助您。",
    "ms": "Maaf, saya menghadapi masalah sekarang. Saya telah meminta pasukan kami membantu anda.",
    "ta": "மன்னிக்கவும், இப்போது பதிலளிப்பதில் சிக்கல். உதவ எங்கள் குழுவைக் கேட்டுள்ளேன்.",
    "id": "Maaf, saya sedang mengalami kendala. Saya sudah meminta tim kami membantu Anda.",
}


def say(table: dict[str, str], language: Language | str) -> str:
    return table.get(language, table["en"])
