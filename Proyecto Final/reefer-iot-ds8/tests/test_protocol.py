"""Pruebas del parser de comandos remotos."""
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "firmware")))
import protocol  # noqa: E402


@pytest.mark.parametrize("payload,expected", [
    ("comp on", (None, "comp", ["on"])),
    (b"Compresor OFF", (None, "comp", ["OFF"])),
    ("vent 45", (None, "vent", ["45"])),
    ("perfil FARMA", (None, "profile", ["FARMA"])),
    ("ack", (None, "ack", [])),
    ("msg Hola  puerto", (None, "msg", ["Hola puerto"])),
    ('{"id":"c1","cmd":"sp","args":[5]}', ("c1", "sp", ["5"])),
    ('{"id":"c2","raw":"seal off"}', ("c2", "seal", ["off"])),
    ('{"cmd":"interval","args":10}', (None, "interval", ["10"])),
])
def test_parse_valido(payload, expected):
    assert protocol.parse(payload) == expected


@pytest.mark.parametrize("payload", ["", "volar", "comp", "comp on off", "{malo", "ack ya"])
def test_parse_invalido(payload):
    with pytest.raises(ValueError):
        protocol.parse(payload)


def test_parse_bool():
    assert protocol.parse_bool("ON") and protocol.parse_bool("1")
    assert not protocol.parse_bool("off")
    with pytest.raises(ValueError):
        protocol.parse_bool("tal vez")
