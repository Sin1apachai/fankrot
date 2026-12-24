"""รันแอปในวง LAN ที่บ้านผ่าน HTTPS (มือถือต้องใช้ HTTPS ถึงจะเปิดกล้องได้)

    pip install cryptography
    python serve.py
"""
import datetime
import http.server
import ipaddress
import pathlib
import socket
import ssl

PORT = 8443
HERE = pathlib.Path(__file__).resolve().parent
CERT = HERE / "cert.pem"


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # ไม่ได้ส่งข้อมูล แค่ถามว่าเครื่องใช้ IP ไหน
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def make_cert(ip):
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        raise SystemExit("ยังไม่มี cryptography ให้รันก่อน:  python -m pip install cryptography")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fan-krot.local")])
    now = datetime.datetime.now(datetime.timezone.utc)
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address(ip))]
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .sign(key, hashes.SHA256())
    )
    CERT.write_bytes(
        key.private_bytes(serialization.Encoding.PEM,
                          serialization.PrivateFormat.TraditionalOpenSSL,
                          serialization.NoEncryption())
        + cert.public_bytes(serialization.Encoding.PEM)
    )


class App(http.server.BaseHTTPRequestHandler):
    """ส่งแค่ index.html กับไฟล์ในโฟลเดอร์ ai ไฟล์อื่นคนในวงแลนเปิดไม่ได้"""

    def do_GET(self):
        path = self.path.split("?")[0]
        files = {"/ai/" + f.name: f for f in (HERE / "ai").iterdir() if f.is_file()}
        files["/"] = files["/index.html"] = HERE / "index.html"
        if path not in files:
            return self.send_error(404)
        body = files[path].read_bytes()
        kind = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".json": "application/json"}.get(files[path].suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400" if path.startswith("/ai/") else "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ip = lan_ip()
    make_cert(ip)  # สร้างใหม่ทุกครั้ง เผื่อ IP เปลี่ยน
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT)
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), App)
    # ให้แต่ละ thread จับมือ TLS เอง มือถือที่ค้างจะได้ไม่บล็อกเครื่องอื่น
    server.socket = ctx.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    print(f"\nเปิดบนมือถือ (ต่อ Wi-Fi วงเดียวกัน):  https://{ip}:{PORT}\nกด Ctrl+C เพื่อปิด\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
