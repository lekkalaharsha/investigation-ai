// Every label is shown in Tamil and English (NFR-Use). The Tamil needs review by a native speaker (M8.3).
export type Bilingual = readonly [ta: string, en: string];

export const ERRORS: Record<string, Bilingual> = {
  invalid_credentials: ["பயனர் பெயர் அல்லது கடவுச்சொல் தவறு.", "The username or password is wrong."],
  account_locked: [
    "பல தவறான முயற்சிகளால் கணக்கு பூட்டப்பட்டது. 15 நிமிடம் கழித்து முயலவும் அல்லது நிர்வாகியை அணுகவும்.",
    "Too many wrong attempts locked this account. Try again in 15 minutes, or ask an admin to unlock it.",
  ],
  password_too_short: ["கடவுச்சொல் குறைந்தது 10 எழுத்துகள் இருக்க வேண்டும்.", "Use at least 10 characters for the password."],
  password_too_long: ["கடவுச்சொல் மிக நீளமானது.", "The password is too long. Use at most 128 characters."],
  password_too_simple: ["கடவுச்சொல் மிக எளிது. வேறு எழுத்துகளைச் சேர்க்கவும்.", "The password repeats too few characters. Mix in others."],
  password_contains_username: ["கடவுச்சொல்லில் பயனர் பெயர் இருக்கக் கூடாது.", "The password must not contain the username."],
  passwords_differ: ["இரண்டு கடவுச்சொற்களும் பொருந்தவில்லை.", "The two passwords do not match."],
  username_format: [
    "பயனர் பெயரில் 3 முதல் 64 ஆங்கில எழுத்துகள், எண்கள், புள்ளி அல்லது கோடு மட்டும் பயன்படுத்தவும்.",
    "Use 3 to 64 English letters, numbers, dots or hyphens for the username.",
  ],
  username_taken: ["இந்தப் பயனர் பெயர் ஏற்கனவே உள்ளது.", "This username is already in use."],
  app_not_answering: ["செயலி பதிலளிக்கவில்லை. மூடி மீண்டும் திறக்கவும்.", "The app is not answering. Close it and open it again."],
  internal_error: [
    "செயல் முடியவில்லை; எதுவும் சேமிக்கப்படவில்லை. மீண்டும் முயலவும்.",
    "That did not work and nothing was saved. Try again.",
  ],
};

export const ACTIONS: Record<string, Bilingual> = {
  app_started: ["செயலி தொடங்கியது", "App started"],
  admin_created: ["முதல் நிர்வாகி உருவாக்கப்பட்டார்", "First admin created"],
  user_created: ["பயனர் உருவாக்கப்பட்டார்", "User created"],
  login_ok: ["உள்நுழைந்தார்", "Logged in"],
  login_failed: ["உள்நுழைவு தோல்வி", "Login failed"],
  session_locked: ["திரை பூட்டப்பட்டது", "Screen locked"],
  session_unlocked: ["திரை திறக்கப்பட்டது", "Screen unlocked"],
  unlock_failed: ["திரை திறப்பு தோல்வி", "Unlock failed"],
  logout: ["வெளியேறினார்", "Logged out"],
  lockout_reset: ["கணக்குப் பூட்டு நீக்கப்பட்டது", "Account unlocked by admin"],
  audit_exported: ["தணிக்கைப் பதிவு ஏற்றுமதி", "Audit log exported"],
};

export const ROLES: Record<string, Bilingual> = {
  io: ["விசாரணை அதிகாரி", "Investigating Officer"],
  admin: ["நிர்வாகி", "Admin"],
};

export function T({ t }: { t: Bilingual }) {
  return (
    <span className="t">
      <span lang="ta">{t[0]}</span>
      <span lang="en">{t[1]}</span>
    </span>
  );
}

export function ErrorNote({ code }: { code: string }) {
  if (!code) return null;
  return (
    <p className="note bad" role="alert">
      <T t={ERRORS[code] ?? ERRORS.internal_error!} />
    </p>
  );
}
