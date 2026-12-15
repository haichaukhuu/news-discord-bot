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
        "terms": ["technology", "công nghệ", "tech", "ai", "artificial intelligence", "trí tuệ nhân tạo", "startup", "software", "smartphone"],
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
