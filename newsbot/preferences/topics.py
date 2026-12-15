"""Built-in topics users can follow.

Each topic has a label and match terms (English and Vietnamese). An article
matches a topic when its category/tags name the topic, or when its title or
summary contains one of the terms. Terms are a first guess: tune freely.
"""

from __future__ import annotations

TOPICS: dict[str, dict] = {
    "vietnam": {
        "label": "Vietnam",
        "terms": ["vietnam", "việt nam", "hanoi", "hà nội", "ho chi minh", "tp.hcm", "sài gòn", "saigon", "đà nẵng"],
    },
    "world": {
        "label": "World",
        "terms": ["world", "thế giới", "international", "quốc tế", "global"],
    },
    "politics": {
        "label": "Politics",
        "terms": ["politics", "chính trị", "election", "bầu cử", "government", "chính phủ", "quốc hội", "parliament"],
    },
    "business": {
        "label": "Business & economy",
        "terms": ["business", "kinh doanh", "economy", "kinh tế", "market", "thị trường", "stock", "chứng khoán", "bank", "ngân hàng"],
    },
    "technology": {
        "label": "Technology",
        "terms": ["technology", "công nghệ", "tech", "startup", "software", "smartphone", "chip", "semiconductor", "bán dẫn", "apple", "google", "microsoft"],
    },
    "ai": {
        "label": "AI",
        "terms": ["ai", "artificial intelligence", "trí tuệ nhân tạo", "machine learning", "openai", "chatgpt", "llm", "chatbot", "nvidia", "anthropic", "gemini"],
    },
    "finance": {
        "label": "Finance",
        "terms": ["finance", "tài chính", "stock", "chứng khoán", "vn-index", "bank", "ngân hàng", "interest rate", "lãi suất", "gold price", "giá vàng", "crypto", "bitcoin", "fed", "investment", "đầu tư"],
    },
    "economy": {
        "label": "Economics",
        "terms": ["economy", "economic", "economics", "kinh tế", "gdp", "inflation", "lạm phát", "trade", "thương mại", "tariff", "thuế quan", "export", "xuất khẩu", "recession"],
    },
    "jobs": {
        "label": "Job market",
        "terms": ["job market", "jobs", "employment", "unemployment", "việc làm", "thất nghiệp", "tuyển dụng", "hiring", "layoff", "layoffs", "sa thải", "lao động", "labor market", "salary", "lương"],
    },
    "general": {
        "label": "General news",
        # Matches every article at a low weight, so it fills the digest
        # around the more specific topics instead of filtering anything out.
        "terms": [],
        "match_all": True,
    },
    "science": {
        "label": "Science",
        "terms": ["science", "khoa học", "research", "nghiên cứu", "space", "vũ trụ", "climate", "khí hậu"],
    },
    "health": {
        "label": "Health",
        "terms": ["health", "sức khỏe", "y tế", "hospital", "bệnh viện", "disease", "dịch bệnh", "vaccine"],
    },
    "sports": {
        "label": "Sports",
        "terms": ["sport", "thể thao", "football", "bóng đá", "soccer", "v-league", "olympic", "tennis"],
    },
    "entertainment": {
        "label": "Entertainment",
        "terms": ["entertainment", "giải trí", "movie", "phim", "music", "âm nhạc", "celebrity", "showbiz"],
    },
    "education": {
        "label": "Education",
        "terms": ["education", "giáo dục", "university", "đại học", "school", "trường học", "exam", "thi"],
    },
}

# The owner's chosen topics (Dec 2026): new users start with these.
DEFAULT_TOPICS = ["technology", "ai", "finance", "business", "economy", "jobs", "education", "general"]

# Starter keywords (Claude's picks; the owner said keywords are up to us).
# A keyword match ranks above a topic match.
DEFAULT_KEYWORDS = [
    "vn-index", "lãi suất", "interest rate", "fdi", "startup", "openai", "nvidia",
    "layoffs", "sa thải", "tuyển dụng", "học bổng", "scholarship",
]
