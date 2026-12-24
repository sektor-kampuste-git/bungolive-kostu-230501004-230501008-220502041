def display_name(value):
    name = " ".join(value.split())
    if len(name) > 64 or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise ValueError("Görünen ad en fazla 64 karakter olmalı ve geçerli karakterler içermeli.")
    return name or None
