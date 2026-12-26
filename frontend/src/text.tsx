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
  crime_no_missing: ["குற்ற எண்ணை உள்ளிடவும்.", "Enter the crime number."],
  station_missing: ["காவல் நிலையத்தை உள்ளிடவும்.", "Enter the police station."],
  district_missing: ["மாவட்டத்தை உள்ளிடவும்.", "Enter the district."],
  incident_date_in_future: ["சம்பவ தேதி எதிர்காலத்தில் இருக்கக் கூடாது.", "The incident date cannot be in the future."],
  crime_no_taken: ["இந்தக் குற்ற எண்ணில் உங்களுக்கு ஏற்கனவே ஒரு வழக்கு உள்ளது.", "You already have a case with this crime number."],
  case_closed: ["இந்த வழக்கு முடிக்கப்பட்டுள்ளது. மாற்ற முதலில் மீண்டும் திறக்கவும்.", "This case is closed. Reopen it to make changes."],
  case_not_found: ["வழக்கு கிடைக்கவில்லை.", "This case was not found."],
  folder_not_found: ["கோப்புறை கிடைக்கவில்லை. பென் டிரைவ் இணைக்கப்பட்டுள்ளதா எனப் பார்க்கவும்.", "The folder was not found. Check that the drive is connected."],
  folder_not_local: ["நெட்வொர்க் கோப்புறைகளைப் பயன்படுத்த முடியாது. இந்தக் கணினிக்கு நகலெடுக்கவும்.", "Network folders cannot be used. Copy the files to this computer or a connected drive first."],
  folder_overlaps_app: ["இந்தக் கோப்புறையில் செயலியின் சொந்தத் தரவு உள்ளது. வழக்கின் கோப்புறையை மட்டும் தேர்ந்தெடுக்கவும்.", "This folder contains the app's own data. Pick only the case's folder."],
  folder_is_link: ["இது வேறு இடத்திற்கான இணைப்பு. உண்மையான கோப்புறையைத் தேர்ந்தெடுக்கவும்.", "This is a link to another place. Pick the real folder."],
  folder_in_use: ["இந்தக் கோப்புறை உங்கள் வேறொரு வழக்கில் பயன்படுத்தப்படுகிறது.", "This folder belongs to another of your cases, or contains its folder."],
  folder_fixed: ["கோப்புகள் இறக்குமதி செய்யப்பட்டதால் கோப்புறையை மாற்ற முடியாது.", "Files were already imported, so the folder cannot be changed."],
  too_many_files: ["5000-க்கும் மேற்பட்ட கோப்புகள் உள்ளன. வழக்கின் கோப்புறையை மட்டும் தேர்ந்தெடுக்கவும்.", "There are more than 5000 files here. Pick only the case's folder."],
  scan_running: ["கோப்புறை ஏற்கனவே படிக்கப்படுகிறது. சற்று காத்திருக்கவும்.", "The folder is already being read. Wait a moment."],
  file_not_ready: ["தேர்ந்தெடுத்த கோப்புகளில் ஒன்று இறக்குமதிக்குத் தயாராக இல்லை.", "One of the selected files is not ready to import."],
  same_file_twice: ["ஒரே கோப்பு இரண்டு முறை தேர்ந்தெடுக்கப்பட்டுள்ளது.", "The same file content is selected twice."],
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
  case_created: ["வழக்கு உருவாக்கப்பட்டது", "Case created"],
  case_opened: ["வழக்கு திறக்கப்பட்டது", "Case opened"],
  case_updated: ["வழக்கு விவரம் மாற்றப்பட்டது", "Case details changed"],
  case_closed: ["வழக்கு முடிக்கப்பட்டது", "Case closed"],
  case_reopened: ["வழக்கு மீண்டும் திறக்கப்பட்டது", "Case reopened"],
  folder_assigned: ["கோப்புறை தேர்ந்தெடுக்கப்பட்டது", "Evidence folder chosen"],
  folder_changed: ["கோப்புறை மாற்றப்பட்டது", "Evidence folder changed"],
  scan_started: ["கோப்புறையைப் படிக்கத் தொடங்கியது", "Folder check started"],
  scan_done: ["கோப்புறை படிக்கப்பட்டது", "Folder checked"],
  evidence_changed: ["ஆதாரக் கோப்பு மாறியுள்ளது", "Evidence file has changed"],
  file_type_corrected: ["பதிவு வகை திருத்தப்பட்டது", "Record type corrected"],
  parse_confirmed: ["இறக்குமதி உறுதி செய்யப்பட்டது", "Import confirmed"],
  audit_exported: ["தணிக்கைப் பதிவு ஏற்றுமதி", "Audit log exported"],
};

export const ROLES: Record<string, Bilingual> = {
  io: ["விசாரணை அதிகாரி", "Investigating Officer"],
  admin: ["நிர்வாகி", "Admin"],
};

export const RECORD_TYPES: Record<string, Bilingual> = {
  cdr: ["அழைப்புப் பதிவு", "Call records (CDR)"],
  ipdr: ["இணையப் பதிவு", "Internet records (IPDR)"],
  caf: ["சந்தாதாரர் படிவம்", "Subscriber form (CAF)"],
  bank: ["வங்கி அறிக்கை", "Bank statement"],
  other: ["மற்றவை", "Other"],
  unknown: ["தெரியவில்லை", "Unknown"],
};

export const STATUSES: Record<string, Bilingual> = {
  ready: ["தயார்", "Ready"],
  needs_ocr: ["OCR தேவை", "Needs OCR"],
  unsupported: ["ஆதரிக்கப்படவில்லை", "Not supported"],
  unreadable: ["படிக்க முடியவில்லை", "Cannot be read"],
  queued: ["இறக்குமதிக்குக் காத்திருக்கிறது", "Waiting to be imported"],
  parsed: ["இறக்குமதி முடிந்தது", "Imported"],
  failed: ["இறக்குமதி தோல்வி", "Import failed"],
  changed: ["முதலில் படித்த பின் மாறியது", "Changed after first read"],
  unverified: ["இப்போது சரிபார்க்க முடியவில்லை", "Could not be checked now"],
  missing: ["கோப்புறையில் காணவில்லை", "No longer in the folder"],
};

export const REASONS: Record<string, Bilingual> = {
  empty_file: ["கோப்பு காலியாக உள்ளது", "The file is empty"],
  damaged_file: ["கோப்பு சேதமடைந்துள்ளது", "The file is damaged"],
  password_protected: ["கடவுச்சொல்லால் பூட்டப்பட்டுள்ளது", "It is protected by a password"],
  too_large: ["கோப்பு மிகப் பெரியது", "The file is too large"],
  in_use_or_no_permission: ["வேறு செயலி பயன்படுத்துகிறது அல்லது அனுமதி இல்லை", "Another program is using it, or you have no permission"],
  online_only: ["இணையத்தில் மட்டும் உள்ளது; முதலில் பதிவிறக்கவும்", "It is stored online only; download it first"],
  link_not_followed: ["வேறு இடத்திற்கான இணைப்பு", "It is a link to another place"],
  word_document: ["Word ஆவணம்", "It is a Word document"],
  archive: ["சுருக்கக் கோப்பு; முதலில் பிரித்தெடுக்கவும்", "It is an archive; unpack it first"],
  web_page: ["வலைப்பக்கம்; Excel-ல் திறந்து XLSX ஆகச் சேமிக்கவும்", "It is a web page; open a copy in Excel and save it as XLSX"],
  unknown_format: ["அறியப்படாத கோப்பு வகை", "Unknown file format"],
  scanned_pdf: ["படமாக ஸ்கேன் செய்யப்பட்ட PDF", "Scanned PDF without text"],
  image: ["படம்", "It is a picture"],
};

export const time = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "medium" });
export const day = new Intl.DateTimeFormat("en-IN", { timeZone: "UTC", dateStyle: "medium" });
export const size = (bytes: number) =>
  bytes < 1024 ? `${bytes} B` : bytes < 1024 ** 2 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1024 ** 2).toFixed(1)} MB`;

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
