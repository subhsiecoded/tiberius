import { randomBytes } from "node:crypto";

const BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
let bits = 0;
let value = 0;
let secret = "";
for (const byte of randomBytes(20)) {
    value = (value << 8) | byte;
    bits += 8;
    while (bits >= 5) {
        secret += BASE32[(value >>> (bits - 5)) & 31];
        bits -= 5;
    }
}
const account = process.argv[2] || "subhasish5702@gmail.com";
const uri = `otpauth://totp/${encodeURIComponent(`tiberius:${account}`)}?secret=${secret}&issuer=tiberius&algorithm=SHA1&digits=6&period=30`;
console.log("1. In Google Authenticator, Microsoft Authenticator, 1Password or Authy, add an account by setup key:");
console.log(`   Account: tiberius   Key: ${secret.match(/.{1,4}/g).join(" ")}   Type: time based`);
console.log("   (or turn this into a QR code locally:", uri, ")");
console.log("2. In Vercel > Settings > Environment Variables, add TERMINAL_TOTP_SECRET =", secret);
console.log("3. Redeploy. Sign-in will then ask for the emailed code AND the 6-digit authenticator code.");
console.log("Keep the key private; anyone with it can generate authenticator codes.");
