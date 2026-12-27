import base64
import hashlib
import os
import struct
import bcrypt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
import config

_CCV1_PREFIX = "CCV1:"
_CDE_PREFIX = "CDE1:"
_SALT_LEN = 16
_NONCE_LEN = 12
_CHAFF_LEN = 64
_BUCKET_SIZE = 256


# details of the appointment, so a note only opens where it belongs
def _build_aad(appointment_id=0, patient_id=0, doctor_id=0):
    return f"appt={appointment_id}|patient={patient_id}|doctor={doctor_id}".encode("utf-8")


# make three separate keys from FERNET_KEY: one for AES, one for ChaCha20, one for mixing
def _derive_keys(master_key_bytes, salt, aad):
    k_aes = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"clinic-ccv1-aes256gcm|" + aad,
    ).derive(master_key_bytes)

    k_chacha = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"clinic-ccv1-chacha20poly1305|" + aad,
    ).derive(master_key_bytes)

    k_perm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"clinic-ccv1-chaffperm|" + aad,
    ).derive(master_key_bytes)

    return k_aes, k_chacha, k_perm


# keys for notes saved in our older CDE1 format
def _derive_cde1_keys(master_key_bytes, salt, aad):
    k_aes = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"clinic-cde-v1-aes256gcm|" + aad,
    ).derive(master_key_bytes)
    k_chacha = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        info=b"clinic-cde-v1-chacha20poly1305|" + aad,
    ).derive(master_key_bytes)
    return k_aes, k_chacha


# fill the note with random bytes up to a multiple of 256, so its length is hidden
# the first 4 bytes store the real length
def _pad_to_bucket(raw_bytes):
    payload = struct.pack(">I", len(raw_bytes)) + raw_bytes
    rem = len(payload) % _BUCKET_SIZE
    pad_len = (_BUCKET_SIZE - rem) if rem != 0 else 0
    return payload + os.urandom(pad_len)


# remove the padding and return the real note
def _unpad_bucket(padded_bytes):
    if len(padded_bytes) < 4:
        raise ValueError("Invalid padded plaintext.")
    orig_len = struct.unpack(">I", padded_bytes[:4])[0]
    if 4 + orig_len > len(padded_bytes):
        raise ValueError("Corrupted plaintext length header.")
    return padded_bytes[4 : 4 + orig_len]


# shuffle the positions 0 to length-1 (Fisher-Yates), the same key always gives the same order
def _keyed_permutation(k_perm, length):
    indices = list(range(length))
    counter = 0
    pool = b""
    pool_pos = 0

    def next_u32():
        nonlocal counter, pool, pool_pos
        if pool_pos + 4 > len(pool):
            pool = hashlib.sha256(k_perm + struct.pack(">I", counter)).digest()
            counter += 1
            pool_pos = 0
        val = struct.unpack(">I", pool[pool_pos : pool_pos + 4])[0]
        pool_pos += 4
        return val

    for i in range(length - 1, 0, -1):
        j = next_u32() % (i + 1)
        indices[i], indices[j] = indices[j], indices[i]
    return indices


# add 64 random bytes (chaff) and shuffle everything
def _interleave_with_chaff(inner_ct, k_perm):
    chaff = os.urandom(_CHAFF_LEN)
    combined = inner_ct + chaff
    perm = _keyed_permutation(k_perm, len(combined))
    frame = bytearray(len(combined))
    for idx, target_pos in enumerate(perm):
        frame[target_pos] = combined[idx]
    return bytes(frame)


# undo the shuffle and drop the random bytes
def _deinterleave_chaff(frame, k_perm):
    if len(frame) <= _CHAFF_LEN:
        raise ValueError("Invalid chaff frame length.")
    perm = _keyed_permutation(k_perm, len(frame))
    combined = bytearray(len(frame))
    for idx, target_pos in enumerate(perm):
        combined[idx] = frame[target_pos]
    return bytes(combined[:-_CHAFF_LEN])


# hash a password using bcrypt if encryption is enabled
def hash_password(password):
    if not config.ENCRYPTION:
        return password
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed_bytes = bcrypt.hashpw(password_bytes, salt)
    return hashed_bytes.decode("utf-8")


# check a password against the saved hash
def check_password(password, hashed):
    if not config.ENCRYPTION:
        return password == hashed
    password_bytes = password.encode("utf-8")
    # bcrypt raises an error above 72 bytes, so treat it as a wrong password
    if len(password_bytes) > 72:
        return False
    hashed_bytes = hashed.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)


# encrypt a note with ClinicChaff-v1: pad, AES-256-GCM, mix in random bytes, ChaCha20-Poly1305
def encrypt_note(text, appointment_id=0, patient_id=0, doctor_id=0):
    if not config.ENCRYPTION:
        return text
    master_key = config.FERNET_KEY.encode("utf-8")
    aad = _build_aad(appointment_id, patient_id, doctor_id)
    salt = os.urandom(_SALT_LEN)
    nonce_aes = os.urandom(_NONCE_LEN)
    nonce_chacha = os.urandom(_NONCE_LEN)

    k_aes, k_chacha, k_perm = _derive_keys(master_key, salt, aad)

    padded_plain = _pad_to_bucket(text.encode("utf-8"))
    inner_ct = AESGCM(k_aes).encrypt(nonce_aes, padded_plain, aad)
    chaff_frame = _interleave_with_chaff(inner_ct, k_perm)
    outer_ct = ChaCha20Poly1305(k_chacha).encrypt(nonce_chacha, chaff_frame, aad)

    blob = salt + nonce_aes + nonce_chacha + outer_ct
    encoded = base64.urlsafe_b64encode(blob).decode("utf-8")
    return _CCV1_PREFIX + encoded


# decrypt a note, also opens notes saved in the older CDE1 and Fernet formats
def decrypt_note(text, appointment_id=0, patient_id=0, doctor_id=0):
    if not config.ENCRYPTION:
        return text
    master_key = config.FERNET_KEY.encode("utf-8")
    aad = _build_aad(appointment_id, patient_id, doctor_id)

    if text.startswith(_CCV1_PREFIX):
        payload = base64.urlsafe_b64decode(text[len(_CCV1_PREFIX):].encode("utf-8"))
        header_len = _SALT_LEN + _NONCE_LEN + _NONCE_LEN
        if len(payload) <= header_len:
            raise ValueError("Invalid CCV1 ciphertext envelope.")

        salt = payload[:_SALT_LEN]
        nonce_aes = payload[_SALT_LEN : _SALT_LEN + _NONCE_LEN]
        nonce_chacha = payload[_SALT_LEN + _NONCE_LEN : header_len]
        outer_ct = payload[header_len:]

        k_aes, k_chacha, k_perm = _derive_keys(master_key, salt, aad)
        chaff_frame = ChaCha20Poly1305(k_chacha).decrypt(nonce_chacha, outer_ct, aad)
        inner_ct = _deinterleave_chaff(chaff_frame, k_perm)
        padded_plain = AESGCM(k_aes).decrypt(nonce_aes, inner_ct, aad)
        return _unpad_bucket(padded_plain).decode("utf-8")

    if text.startswith(_CDE_PREFIX):
        payload = base64.urlsafe_b64decode(text[len(_CDE_PREFIX):].encode("utf-8"))
        header_len = _SALT_LEN + _NONCE_LEN + _NONCE_LEN
        if len(payload) <= header_len:
            raise ValueError("Invalid CDE1 ciphertext envelope.")
        salt = payload[:_SALT_LEN]
        nonce_aes = payload[_SALT_LEN : _SALT_LEN + _NONCE_LEN]
        nonce_chacha = payload[_SALT_LEN + _NONCE_LEN : header_len]
        outer_ct = payload[header_len:]
        k_aes, k_chacha = _derive_cde1_keys(master_key, salt, aad)
        inner_ct = ChaCha20Poly1305(k_chacha).decrypt(nonce_chacha, outer_ct, aad)
        return AESGCM(k_aes).decrypt(nonce_aes, inner_ct, aad).decode("utf-8")

    fernet = Fernet(master_key)
    return fernet.decrypt(text.encode("utf-8")).decode("utf-8")
