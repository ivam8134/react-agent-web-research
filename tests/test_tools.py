"""Offline tests for the tools (no internet needed)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from tools import calc, read, clean_ddg_url


def test_calc_basic():
    assert calc("2+3*4") == "14"
    assert calc("0.17*2350") == "399.5"
    assert calc("-(2+3)") == "-5"

def test_calc_refuses_code():
    assert calc("__import__('os').system('ls')").startswith("Calc error")
    assert calc("open('x')").startswith("Calc error")

def test_calc_invalid_and_zero():
    assert calc("2+").startswith("Calc error")
    assert calc("1/0").startswith("Calc error")
    assert calc("2**1000").startswith("Calc error")

def test_read_invalid_url():
    assert read("not a url").startswith("Read error")
    assert read("ftp://x.com").startswith("Read error")

def test_clean_ddg_url():
    href = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fen.wikipedia.org%2Fwiki%2FCanberra&rut=abc"
    assert clean_ddg_url(href) == "https://en.wikipedia.org/wiki/Canberra"


def test_read_blocks_local_and_private_addresses():
    """The read tool must refuse localhost and private-network URLs (SSRF protection)."""
    for url in ["http://localhost:8080/", "http://127.0.0.1/", "http://192.168.1.1/admin",
                "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data/"]:
        assert read(url).startswith("Read error: this address is not allowed")


def test_is_public_url_rejects_bad_schemes():
    """Only http and https URLs are accepted."""
    from tools import is_public_url
    assert not is_public_url("file:///etc/passwd")
    assert not is_public_url("ftp://example.com/")
