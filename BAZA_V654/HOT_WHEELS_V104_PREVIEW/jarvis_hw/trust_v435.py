import os, ssl, subprocess, sys

def context():
    ctx = ssl.create_default_context()
    if sys.platform == 'darwin' and not os.getenv('SSL_CERT_FILE'):
        roots = subprocess.check_output(['/usr/bin/security','find-certificate','-a','-p',
            '/System/Library/Keychains/SystemRootCertificates.keychain'],
            timeout=5, stderr=subprocess.DEVNULL)
        ctx.load_verify_locations(cadata=roots.decode('ascii'))
    if not ctx.check_hostname or ctx.verify_mode != ssl.CERT_REQUIRED:
        raise ssl.SSLError('Verified TLS required')
    return ctx
