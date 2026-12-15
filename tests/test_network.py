from rtkcaster.network import classify_interface


def test_classify_tailscale():
    assert classify_interface(
        "tailscale0",
        "100.64.1.2",
    ) == "tailscale"


def test_classify_linux_ethernet():
    assert classify_interface(
        "eth0",
        "192.168.1.2",
    ) == "ethernet"


def test_classify_windows_ethernet():
    assert classify_interface(
        "Ethernet",
        "192.168.1.2",
    ) == "ethernet"


def test_classify_wifi():
    assert classify_interface(
        "wlan0",
        "192.168.1.5",
    ) == "wifi"
