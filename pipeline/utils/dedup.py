from simhash import Simhash
def simhash_value(text: str) -> int:
    return Simhash(text.split()).value
def is_near_duplicate(h1: int, h2: int, max_hamming: int = 3) -> bool:
    return (h1 ^ h2).bit_count() <= max_hamming
