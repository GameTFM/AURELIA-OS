'use strict';
/**
 * Local security: app lock (PIN) and optional encryption-at-rest for the
 * SQLite database. Nothing here ever leaves the machine.
 *
 * Vault file (vault.json) holds only verifier material:
 *   { lockEnabled, pinSalt, pinHash, encryptDb, dbSalt }
 */
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const KDF = { N: 16384, r: 8, p: 1, keyLen: 32 };
const MAGIC = Buffer.from('AURV1');

function scrypt(password, salt) {
  return crypto.scryptSync(password.normalize('NFKC'), salt, KDF.keyLen, {
    N: KDF.N, r: KDF.r, p: KDF.p, maxmem: 128 * 1024 * 1024,
  });
}

class Vault {
  constructor(vaultPath) {
    this.path = vaultPath;
    this.state = this._read();
    this.key = null; // in-memory only, cleared on lock
  }

  _read() {
    try {
      return JSON.parse(fs.readFileSync(this.path, 'utf8'));
    } catch {
      return { lockEnabled: false, pinSalt: '', pinHash: '', encryptDb: false, dbSalt: '' };
    }
  }

  _write() {
    fs.writeFileSync(this.path, JSON.stringify(this.state, null, 2), { mode: 0o600 });
  }

  snapshot() {
    return {
      lockEnabled: !!this.state.lockEnabled,
      encryptDb: !!this.state.encryptDb,
      unlocked: !!this.key || !this.state.lockEnabled,
    };
  }

  setPin(pin) {
    if (typeof pin !== 'string' || pin.length < 4) throw new Error('PIN must be at least 4 characters.');
    const salt = crypto.randomBytes(16);
    this.state.pinSalt = salt.toString('hex');
    this.state.pinHash = scrypt(pin, salt).toString('hex');
    this.state.lockEnabled = true;
    this._write();
    return this.snapshot();
  }

  clearPin(pin) {
    if (this.state.lockEnabled && !this.verifyPin(pin)) throw new Error('Incorrect PIN.');
    this.state.lockEnabled = false;
    this.state.pinSalt = '';
    this.state.pinHash = '';
    this._write();
    return this.snapshot();
  }

  verifyPin(pin) {
    if (!this.state.lockEnabled) return true;
    if (typeof pin !== 'string') return false;
    const expected = Buffer.from(this.state.pinHash, 'hex');
    const actual = scrypt(pin, Buffer.from(this.state.pinSalt, 'hex'));
    return expected.length === actual.length && crypto.timingSafeEqual(expected, actual);
  }

  /** Unlock session key. For encrypted databases the key is derived from the PIN. */
  unlock(pin) {
    if (!this.verifyPin(pin)) throw new Error('Incorrect PIN.');
    this.key = this.state.encryptDb
      ? scrypt(`${pin}:db`, Buffer.from(this.state.dbSalt, 'hex'))
      : null;
    return this.snapshot();
  }

  lock() {
    this.key = null;
  }

  enableEncryption(pin) {
    if (!this.verifyPin(pin)) throw new Error('Incorrect PIN.');
    if (this.state.encryptDb) return this.snapshot();
    this.state.dbSalt = crypto.randomBytes(16).toString('hex');
    this.state.encryptDb = true;
    this.key = scrypt(`${pin}:db`, Buffer.from(this.state.dbSalt, 'hex'));
    this._write();
    return this.snapshot();
  }

  disableEncryption(pin) {
    if (!this.verifyPin(pin)) throw new Error('Incorrect PIN.');
    this.state.encryptDb = false;
    this.state.dbSalt = '';
    this.key = null;
    this._write();
    return this.snapshot();
  }

  encrypt(plain) {
    if (!this.state.encryptDb) return plain;
    if (!this.key) throw new Error('Vault is locked.');
    const iv = crypto.randomBytes(12);
    const cipher = crypto.createCipheriv('aes-256-gcm', this.key, iv);
    const body = Buffer.concat([cipher.update(plain), cipher.final()]);
    return Buffer.concat([MAGIC, iv, cipher.getAuthTag(), body]);
  }

  decrypt(stored) {
    if (!this.state.encryptDb) return stored;
    if (!this.key) throw new Error('Vault is locked.');
    if (stored.subarray(0, MAGIC.length).compare(MAGIC) !== 0) {
      throw new Error('Database file is not in the encrypted vault format.');
    }
    const iv = stored.subarray(MAGIC.length, MAGIC.length + 12);
    const tag = stored.subarray(MAGIC.length + 12, MAGIC.length + 28);
    const body = stored.subarray(MAGIC.length + 28);
    const decipher = crypto.createDecipheriv('aes-256-gcm', this.key, iv);
    decipher.setAuthTag(tag);
    return Buffer.concat([decipher.update(body), decipher.final()]);
  }
}

function createVault(vaultPath) {
  const dir = path.dirname(vaultPath);
  fs.mkdirSync(dir, { recursive: true });
  return new Vault(vaultPath);
}

module.exports = { Vault, createVault };
