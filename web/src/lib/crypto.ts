import "server-only";
import { createCipheriv, randomBytes } from "node:crypto";

/** AES-256-GCM -> base64(iv[12] | ciphertext | tag[16]). The engine decrypts it with the same CREDENTIALS_KEY. */
export function encryptSecret(value: Record<string, string>): string {
  const key = Buffer.from(process.env.CREDENTIALS_KEY ?? "", "base64");
  if (key.length !== 32) throw new Error("CREDENTIALS_KEY must be 32 bytes, base64 (openssl rand -base64 32)");
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const ct = Buffer.concat([cipher.update(JSON.stringify(value), "utf8"), cipher.final()]);
  return Buffer.concat([iv, ct, cipher.getAuthTag()]).toString("base64");
}
