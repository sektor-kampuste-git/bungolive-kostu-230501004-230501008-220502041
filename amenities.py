FEATURE_GROUPS = {
    "Havuz ve dinlenme": {
        "private_pool": "Özel havuz",
        "heated_pool": "Isıtmalı havuz",
        "hot_tub": "Jakuzi",
        "fireplace": "Şömine",
    },
    "Konfor ve erişim": {
        "wifi": "Wi-Fi",
        "air_conditioning": "Klima",
        "kitchen": "Mutfak",
        "parking": "Otopark",
        "pets_allowed": "Evcil hayvan kabulü",
    },
    "Manzara ve açık hava": {
        "lake_view": "Göl manzarası",
        "forest_view": "Orman manzarası",
        "private_garden": "Özel bahçe",
        "terrace": "Teras",
        "barbecue": "Barbekü",
    },
}
FEATURES = {key: label for group in FEATURE_GROUPS.values() for key, label in group.items()}
