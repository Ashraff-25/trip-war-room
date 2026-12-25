import hashlib, hmac, os, time
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from .db import User, get_db

SECRET = os.environ["JWT_SECRET"]
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be at least 32 characters")
bearer = HTTPBearer()

def hash_pw(pw, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def check_pw(pw, stored):
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(stored.split(":")[0])), stored)

def token(uid, kind):
    ttl = 900 if kind == "access" else 7 * 86400
    return jwt.encode({"sub": str(uid), "type": kind, "exp": int(time.time()) + ttl, "jti": os.urandom(16).hex()}, SECRET, "HS256")

def decode(t, kind):
    try:
        c = jwt.decode(t, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        if c.get("type") != kind: raise ValueError
        return int(c["sub"])
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "Invalid or expired token")

async def current_user(cred=Depends(bearer), db=Depends(get_db)):
    user = await db.get(User, decode(cred.credentials, "access"))
    if not user: raise HTTPException(401, "Unknown user")
    return user

def require(*roles):
    async def dep(user=Depends(current_user)):
        if user.role not in roles: raise HTTPException(403, "Forbidden")
        return user
    return dep
