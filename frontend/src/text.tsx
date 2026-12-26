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
  session_locked: ["திரை பூட்டப்பட்டது.", "The screen was locked."],
  scan_incomplete: ["கோப்புறைச் சரிபார்ப்பு முடியவில்லை. மீண்டும் சரிபார்க்கவும்.", "The folder check did not finish. Check the folder again."],
  mapping_incomplete: ["தேவையான நெடுவரிசைகளைத் தேர்ந்தெடுக்கவும்.", "Choose the columns that are needed, each one only once."],
  model_unavailable: ["மொழி மாதிரி இல்லை. ஒரு பகுப்பாய்வைத் தேர்ந்தெடுக்கவும்.", "No language model is available. Choose an analysis instead."],
  model_failed: ["மாதிரி பதிலளிக்கவில்லை.", "The model did not answer."],
  empty_question: ["ஒரு கேள்வியை எழுதவும்.", "Write a question."],
  question_too_long: ["கேள்வி மிக நீளமாக உள்ளது.", "The question is too long."],
  bad_template: ["இந்த வார்ப்புருவைப் பயன்படுத்த முடியாது.", "This template cannot be used."],
  template_too_large: ["வார்ப்புரு மிகப் பெரியது.", "The template is too large."],
  report_fields_in_letter: ["கடிதத்தில் கோப்புப் பெயர்களோ ஹாஷோ இருக்கக் கூடாது.", "A letter or email must not list source files, hashes or the report disclaimer."],
  unfilled_placeholder: ["நிரப்பப்படாத இடம் உள்ளது.", "The template still has an unfilled placeholder."],
  nothing_imported: ["முதலில் கோப்புகளை இறக்குமதி செய்யவும்.", "Import evidence files before writing a report."],
  document_changed: ["ஆவணம் உருவாக்கிய பிறகு மாற்றப்பட்டுள்ளது.", "This document was changed after it was created."],
  document_not_found: ["ஆவணம் கிடைக்கவில்லை.", "The document was not found."],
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
  chat_answered: ["கேள்விக்குப் பதிலளிக்கப்பட்டது", "Question answered"],
  document_generated: ["ஆவணம் உருவாக்கப்பட்டது", "Document created"],
  template_saved: ["வார்ப்புரு சேமிக்கப்பட்டது", "Template saved"],
  anonymised_export: ["அடையாளம் மறைத்து ஏற்றுமதி", "Anonymised export"],
  password_changed: ["கடவுச்சொல் மாற்றப்பட்டது", "Password changed"],
  password_change_failed: ["கடவுச்சொல் மாற்றம் தோல்வி", "Password change failed"],
  folder_moved: ["கோப்புறை இடம் மாற்றப்பட்டது", "Evidence folder found at a new place"],
  layout_confirmed: ["நெடுவரிசைகள் உறுதி செய்யப்பட்டன", "Columns confirmed"],
  file_parsed: ["கோப்பு இறக்குமதி செய்யப்பட்டது", "File imported"],
  file_parse_failed: ["கோப்பு இறக்குமதி தோல்வி", "File import failed"],
  parse_done: ["இறக்குமதி முடிந்தது", "Import finished"],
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
  bad_name: ["கோப்பின் பெயரைப் படிக்க முடியவில்லை; பெயரை மாற்றவும்", "The file name cannot be read; rename a copy"],
  system_folder: ["Windows-இன் சொந்தக் கோப்புறை; திறக்கப்படவில்லை", "A Windows system folder; it was not opened"],
  unknown_layout: ["நெடுவரிசைகள் அடையாளம் காணப்படவில்லை", "The columns were not recognised"],
  changed_since_scan: ["பட்டியலிட்ட பிறகு கோப்பு மாறியது; கோப்புறையை மீண்டும் சரிபார்க்கவும்", "The file changed after it was listed; check the folder again"],
  file_missing: ["கோப்பு கிடைக்கவில்லை", "The file was not found"],
  folder_not_found: ["கோப்புறை கிடைக்கவில்லை", "The folder was not found"],
  too_many_rows: ["கோப்பில் மிக அதிக வரிசைகள் உள்ளன", "The file has too many rows"],
  reader_crashed: ["கோப்பைப் படிக்கும்போது பிழை", "Reading this file failed"],
  import_failed: ["இறக்குமதி செய்ய முடியவில்லை", "This file could not be imported"],
  unknown_format: ["அறியப்படாத கோப்பு வகை", "Unknown file format"],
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

export const ROW_PROBLEMS: Record<string, Bilingual> = {
  short_row: ["வரிசை முழுமையாக இல்லை", "The row is cut off"],
  bad_date: ["தேதி அல்லது நேரம் தவறு", "The date or time is not valid"],
  bad_duration: ["கால அளவு தவறு", "The duration is not a number"],
  bad_amount: ["தொகை தவறு", "The amount is not a number"],
  missing_amount: ["தொகை இல்லை", "There is no amount"],
  missing_caller: ["அழைத்தவர் எண் இல்லை", "The calling number is missing"],
  missing_called: ["அழைக்கப்பட்ட எண் இல்லை", "The called number is missing"],
  missing_number: ["கைபேசி எண் இல்லை", "The mobile number is missing"],
  missing_ip: ["IP முகவரி இல்லை", "The IP address is missing"],
  bad_ip: ["IP முகவரி தவறு", "The IP address is not valid"],
  bad_port: ["போர்ட் எண் தவறு", "The port is not valid"],
  bad_volume: ["தரவு அளவு தவறு", "The data volume is not a number"],
  unreadable_line: ["வரியைப் படிக்க முடியவில்லை", "The line could not be read"],
  unknown_direction: ["வரவா பற்றா எனத் தெரியவில்லை", "It is not clear whether this is a debit or a credit"],
};

export const WARNINGS: Record<string, (n: number) => Bilingual> = {
  repeated_header: (n) => [`தலைப்பு வரி ${n} முறை மீண்டும் வந்தது`, `The header line was repeated ${n} time(s)`],
  number_lost_precision: (n) => [
    `${n} வரிசைகளில் நீண்ட எண்கள் Excel-ஆல் சுருக்கப்பட்டுள்ளன; மூலக் கோப்பைக் கேட்கவும்`,
    `${n} row(s) have long numbers that Excel rounded off; ask for the original export`,
  ],
  balance_mismatch: (n) => [
    `${n} இடங்களில் இருப்புத் தொகை பொருந்தவில்லை`,
    `The running balance does not add up in ${n} place(s): a row may be missing or altered`,
  ],
  sheets_not_read: (n) => [`${n} தாள்(கள்) படிக்கப்படவில்லை`, `${n} other sheet(s) in this file were not read`],
};

export const COLUMNS: Record<string, Bilingual> = {
  a_party: ["அழைத்தவர் எண்", "Calling number"],
  b_party: ["அழைக்கப்பட்ட எண்", "Called number"],
  date: ["தேதி", "Date"],
  time: ["நேரம்", "Time"],
  datetime: ["தேதியும் நேரமும்", "Date and time"],
  duration: ["கால அளவு", "Duration"],
  call_type: ["அழைப்பு வகை", "Call type"],
  imei: ["IMEI", "IMEI"],
  imsi: ["IMSI", "IMSI"],
  cell_id: ["செல் ID", "Cell ID"],
  tower: ["கோபுர இடம்", "Tower location"],
  subscriber_id: ["சந்தாதாரர் எண்", "Subscriber"],
  private_ip: ["தனிப்பட்ட IP", "Private IP"],
  private_port: ["தனிப்பட்ட போர்ட்", "Private port"],
  public_ip: ["பொது IP", "Public IP"],
  public_port: ["பொது போர்ட்", "Public port"],
  dest_ip: ["சேருமிட IP", "Destination IP"],
  dest_port: ["சேருமிட போர்ட்", "Destination port"],
  start: ["தொடக்கம்", "Session start"],
  end: ["முடிவு", "Session end"],
  bytes_up: ["அனுப்பிய அளவு", "Bytes sent"],
  bytes_down: ["பெற்ற அளவு", "Bytes received"],
  msisdn: ["கைபேசி எண்", "Mobile number"],
  name: ["பெயர்", "Name"],
  father_spouse: ["தந்தை / துணைவர்", "Father or spouse"],
  dob: ["பிறந்த தேதி", "Date of birth"],
  address: ["முகவரி", "Address"],
  id_type: ["அடையாள ஆவண வகை", "ID type"],
  id_number: ["அடையாள எண்", "ID number"],
  iccid: ["சிம் எண்", "SIM number"],
  imei_activation: ["செயல்படுத்தியபோது IMEI", "IMEI at activation"],
  activation_date: ["செயல்படுத்திய தேதி", "Activation date"],
  operator: ["நிறுவனம்", "Operator"],
  circle: ["வட்டம்", "Circle"],
  value_date: ["மதிப்புத் தேதி", "Value date"],
  narration: ["விவரம்", "Description"],
  reference: ["குறிப்பு எண்", "Reference number"],
  debit: ["பற்று", "Debit"],
  credit: ["வரவு", "Credit"],
  amount: ["தொகை", "Amount"],
  dr_cr: ["பற்று / வரவு", "Debit or credit"],
  balance: ["இருப்பு", "Balance"],
  mode: ["முறை", "Mode"],
};

export const TOOL_NAMES: Record<string, Bilingual> = {
  record_count: ["அழைப்புப் பதிவுகளின் எண்ணிக்கை", "Count call records"],
  top_contacts: ["அதிகத் தொடர்பாளர்கள்", "Top contacts"],
  night_activity: ["இரவு நேரச் செயல்பாடு", "Night-time activity"],
  busiest_day: ["அதிகப் பதிவுகள் உள்ள நாள்", "Busiest day"],
  first_last: ["முதல், கடைசிப் பதிவு", "First and last record"],
  unique_repeat: ["தனித்த, மீண்டும் தொடர்பாளர்கள்", "Unique and repeat contacts"],
  forwarding: ["அழைப்புத் திருப்பிவிடுதல்", "Call forwarding"],
  spikes: ["செயல்பாட்டு அதிகரிப்பு", "Activity spikes"],
  imei_seen: ["IMEI பயன்பாடு", "When an IMEI was used"],
  tower_on: ["ஒரு நாளின் கோபுர இடங்கள்", "Towers on a day"],
  ipdr_lookup: ["IP பயன்படுத்தியவர்", "Who used an IP"],
  subscriber: ["சந்தாதாரர் பெயர்", "Subscriber name"],
  shared_identity: ["பகிரப்பட்ட கருவி / அடையாளம்", "Shared handset or ID"],
  number_profile: ["எண்ணின் சுயவிவரம்", "Number profile"],
  rapid_transfers: ["விரைவாக அனுப்பப்பட்ட பணம்", "Money quickly sent on"],
  round_amounts: ["வட்டத் தொகைப் பரிமாற்றங்கள்", "Round-amount transfers"],
  amount_total: ["மொத்த வரவு / செலவு", "Total credit or debit"],
  largest_transaction: ["மிகப்பெரிய பரிவர்த்தனை", "Largest transaction"],
  transactions_on: ["ஒரு நாளின் பரிவர்த்தனைகள்", "Transactions on a day"],
  call_before_credit: ["அழைப்புக்குப் பின் பெரிய வரவு", "Large credit after a call"],
  next_steps: ["அடுத்த நடவடிக்கைகள்", "What next?"],
  case_summary: ["வழக்குச் சுருக்கம்", "Case summary"],
  cross_case: ["பிற வழக்குகளுடன் தொடர்பு", "Links to my other cases"],
  legal_hints: ["சட்டப் பிரிவுகள் (ஆலோசனை)", "Legal provisions (advisory)"],
};

export const TOOL_FIELDS: Record<string, Bilingual> = {
  number: ["கைபேசி எண்", "Mobile number"],
  with_number: ["மற்ற எண்", "Other number"],
  file: ["கோப்பு", "File"],
  account: ["கணக்கு எண்", "Account number"],
  date_from: ["தொடக்கத் தேதி", "From date"],
  date_to: ["முடிவுத் தேதி", "To date"],
  weekend: ["வார இறுதி மட்டும் (true)", "Weekends only (true)"],
  n: ["எத்தனை", "How many"],
  imei: ["IMEI", "IMEI"],
  ip: ["பொது IP", "Public IP"],
  port: ["போர்ட்", "Port"],
  at: ["தேதி, நேரம்", "Date and time"],
  kind: ["credit / debit", "credit or debit"],
  min_amount: ["குறைந்தபட்சத் தொகை", "Minimum amount"],
  pattern: ["rapid_transfers / round_amounts / shared_identity / forwarding", "Finding"],
};

export const TEMPLATE_FIELDS: Record<string, Bilingual> = {
  addressee: ["பெறுநர்", "Addressed to"],
  records_requested: ["கோரப்படும் பதிவுகள்", "Records requested"],
  period: ["காலம்", "Period"],
  legal_basis: ["சட்ட அடிப்படை", "Legal basis"],
  officer_name_and_rank: ["அதிகாரியின் பெயர், பதவி", "Officer name and rank"],
  findings: ["கண்டறிதல்கள்", "Findings"],
};
