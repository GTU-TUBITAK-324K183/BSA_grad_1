import inspect

# Orijinal fonksiyonu sakla
_old_getsource = inspect.getsource

# Yeni "Güvenli" fonksiyon
def _safe_getsource(object):
    try:
        return _old_getsource(object)
    except OSError:
        # Eğer kaynak kod yoksa hata verme, boş döndür
        return "def dummy(): pass"

# Python'ın beynine bu yeni fonksiyonu kazı
inspect.getsource = _safe_getsource