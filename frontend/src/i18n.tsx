import { createContext, ReactNode, useContext, useEffect, useMemo, useState } from "react";

export type Lang = "en" | "he" | "ar";
export const LANGS: { code: Lang; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "he", label: "HE" },
  { code: "ar", label: "AR" },
];

// English is the source of truth. Hebrew and Arabic fall back to English for any key not translated yet.
// The Hebrew and Arabic text is a first draft and needs review by native speakers (see docs/translations.md).
const en: Record<string, string> = {
  navOverview: "Overview", navSites: "Sites", sitesIntro: "Your TA'AL sites, live from TA'AL.", workersActive: "{a} of {t} workers active", totalSites: "Sites", totalWorkers: "Workers", activeWorkers14d: "Active workers (14 days)", mostActiveSites: "Most active sites this week", tasksCount: "{n} tasks", noRecentActivity: "No activity in the last week.", activeDefinition: "Active = signed in or completed a task in the last 14 days. Tasks = completed in the last 7 days.",
  taalUsername: "TA'AL username", taalSignInHint: "Sign in with your TA'AL editor account.", inviteNoteTaal: "They sign in with their TA'AL editor account. Use the email on that account.", notSignedInYet: "Not signed in yet", userAdded: "User added",
  appName: "TA'AL Work",
  byCard: "Saved card or bank account", payNow: "Pay now", paid: "Paid", cardDetails: "Card details", addCard: "Add card",
  cardUnavailable: "The card form could not load. Check your connection and try again.",
  noChargeable: "Add a card first to pay by card.", autoRenewNote: "When this is on, licenses renew automatically a few days before they expire. The saved card is charged if there is one; otherwise an invoice is issued.",
  uploadFile: "Upload file", currentFile: "Current file", noFile: "No file uploaded", uptimeChecks: "{n} checks in the last {d} days",
  soc2Progress: "In progress: {n} of {total} controls done", adaDraft: "The wording of this report is a draft and has not yet been reviewed by a lawyer.",
  deliveryLog: "Delivery log", channel: "Channel", recipient: "Recipient", sent: "Sent", failed: "Failed", skipped: "Skipped",
  signIn: "Sign in", signOut: "Sign out", email: "Email", password: "Password", forgot: "Forgot password?",
  sendLink: "Send reset link", linkSent: "If that email exists, we sent a link.", backToSignIn: "Back to sign in",
  setPassword: "Set your password", newPassword: "New password", passwordHint: "At least 10 characters.", save: "Save",
  passwordSet: "Password saved. You can sign in now.",
  search: "Search licenses, departments, or users...", alerts: "Alerts", organization: "Organization",
  language: "Language", menu: "Menu", close: "Close", loading: "Loading...", retry: "Try again", cancel: "Cancel",
  confirm: "Confirm", yes: "Yes", no: "No", none: "None", actions: "Actions", status: "Status", name: "Name",
  role: "Role", department: "Department", allDepartments: "All departments", refresh: "Refresh", add: "Add",
  remove: "Remove", download: "Download", back: "Back", next: "Next", total: "Total", sample: "Sample",
  navAccounts: "TA'AL Accounts", navPortfolio: "License Portfolio", navPurchase: "Purchasing Wizard",
  navSeats: "Seat Allocation", navUtilization: "Live Utilization", navBilling: "Billing & POs",
  navRenewal: "Renewal Hub", navAudit: "ADA Audit Log", navAlerts: "Alert Settings", navUsers: "Users",
  kpiTotal: "Total Seats", kpiActive: "Assigned", kpiBuffer: "Buffer", kpiExpiry: "Days to expiration",
  kpiAnnual: "Annual recurring investment", quickActions: "Quick actions", purchaseSeats: "Purchase Seats",
  renewTier: "Renew Tier", exportAda: "Export ADA Audit", contract: "Contract ID", hub: "Hub / Department",
  tier: "Tier", seats: "Seats", used: "In use", expiration: "Expiration",
  statusActive: "Active", statusExpiring: "Expiring soon", statusExpired: "Expired (read-only)",
  statusPending_po: "Pending PO approval",
  step1: "Select tier", step2: "Seat quantity", step3: "Add-on modules", step4: "Checkout",
  seatCount: "Number of seats", term: "Term", years: "years", year: "year", priceNotSet: "Price not set yet",
  year1: "Year 1 investment (SaaS + setup)", recurring: "Year 2+ recurring SaaS", setupFee: "One-time setup",
  termDiscount: "Term discount", vat: "VAT", totalDue: "Total due", payBy: "Payment", byInvoice: "Invoice",
  byPo: "Purchase order", poNumber: "PO number", budgetCode: "Budget code", placeOrder: "Place order",
  orderPlaced: "Order placed", invoiceNumber: "Invoice", payNote: "Pay by invoice, purchase order, or card. Card details go straight to the payment provider and never reach our servers.",
  perSeatMonth: "per user per month",
  deptTree: "Departments", importRoster: "Bulk roster importer", importHelp: "CSV columns: name, job_role, department, device_id",
  chooseCsv: "Choose a CSV file", importNow: "Import roster", workerSeatTable: "Worker-seat mapping", worker: "Worker",
  jobRole: "Job role", device: "Device", lastActive: "Last active", noSeat: "No seat", assign: "Assign seat",
  revoke: "Revoke", reassign: "Reassign", transfer: "Transfer", addWorker: "Add worker", manage: "Manage",
  confirmChange: "This changes who can use the app. Continue?", pickWorker: "Choose a worker", pickLicense: "Choose a license",
  pickDept: "Choose a department", moveSeat: "Also move the seat to",
  utilization: "Seat utilization", idleSeats: "Idle seat detector", idleDays: "No activity for more than {n} days",
  reclaim: "Reclaim", daysIdle: "Days idle", timeline: "Shift activity (last 24 hours)", logins: "Logins",
  steps: "Steps completed", byDepartment: "Active workers by department", noIdle: "No idle seats.", neverSeen: "Never",
  paymentMethods: "Payment methods", billingContact: "Billing contact & tax", contactName: "Contact name",
  contactEmail: "Contact email", taxId: "Tax ID", vatCert: "VAT exemption certificate",
  vatCertNote: "Upload a PDF, PNG or JPG file (up to 5 MB). Staff confirm the exemption after checking it.", autoRenew: "Automatic annual renewal",
  invoices: "Invoice history", purchaseOrders: "Purchase orders", last4: "Last 4 digits", kind: "Type", card: "Card", ach: "ACH bank transfer",
  last4Note: "Enter only the last 4 digits. Full numbers are never stored.", pdf: "PDF",
  renewal: "License renewal", daysRemaining: "{n} days remaining", multiYear: "Lock in a multi-year discount",
  seatExpansion: "Seat expansion", signature: "Type your full name to sign", renewNow: "Renew", renewed: "Renewed until {d}",
  pickContract: "Contract", discount: "discount", minSeats: "Cannot go below {n} seats in use",
  adaTitle: "Assistance event trail", event: "Event", when: "When", sampleData: "Sample data", slaTitle: "Service level",
  notMonitored: "Not monitored yet", uptime: "Uptime", soc2: "SOC 2", soc2NotStarted: "Not started",
  slaNote: "Uptime is the share of checks that succeeded over the last 30 days. SOC 2 progress is tracked internally and is not an audit report.",
  adaNote: "This is a record of assistance events logged by the platform.",
  evStep_guidance: "Step-by-step guidance", evAi_pacing: "AI pacing adjustment", evWhatsapp_sos: "WhatsApp SOS",
  rules: "Trigger rules", ruleCapacity: "Seat capacity reached (%)", ruleIdle: "Idle seat (days without activity)",
  ruleExpiry: "Contract expires in (days)", enabled: "On", email_: "Email", inApp: "In-app", sms: "SMS", whatsapp: "WhatsApp",
  sos: "Emergency SOS escalation", sosHelp: "WhatsApp Red Button presses are routed to these on-call job coaches.",
  phone: "Phone", deliveryNote: "Alerts are shown here and also sent by email, SMS and WhatsApp when those services are set up.",
  notifications: "Recent alerts", adminLog: "Admin activity", who: "Who", action: "Action", target: "Target", details: "Details",
  saved: "Saved.", noAlerts: "No alerts yet.",
  accounts: "TA'AL accounts", accountsIntro: "View data from your TA'AL accounts.", seatsActive: "{a} of {t} seats active",
  sampleBanner: "Sample data. This is not live TA'AL data yet.", liveSource: "Live from TA'AL", updated: "Updated",
  cached: "(cached)", noAccounts: "No accounts are linked to this organization yet.", plan: "Plan", region: "Region",
  tasks7d: "Tasks completed (7 days)", avgSession: "Average session (min)", sos30d: "SOS events (30 days)",
  recentActivity: "Recent activity", linkedAccounts: "Linked accounts", linkAccount: "Link account",
  readOnlyNote: "View only. Changes to TA'AL accounts are not available here yet.",
  users: "Users", addUser: "Add user", invitePending: "Invite sent", resendInvite: "Resend invite", deactivate: "Deactivate",
  activate: "Activate", inviteNote: "New users get a link to set their password.", roleOrg_admin: "Org admin",
  roleJob_coach: "Job coach", rolePlatform_admin: "TA'AL admin",
  statusSuspended: "Suspended", statusUnknown: "Unknown",
};

const he: Record<string, string> = {
  byCard: "כרטיס או חשבון בנק שמורים", payNow: "שלם עכשיו", paid: "שולם", cardDetails: "פרטי כרטיס", addCard: "הוספת כרטיס",
  cardUnavailable: "טופס הכרטיס לא נטען. בדקו את החיבור ונסו שוב.",
  noChargeable: "יש להוסיף כרטיס כדי לשלם בכרטיס.", autoRenewNote: "כשההגדרה פעילה, הרישיונות מתחדשים אוטומטית כמה ימים לפני תפוגתם. אם יש כרטיס שמור הוא יחויב, אחרת תונפק חשבונית.",
  uploadFile: "העלאת קובץ", currentFile: "הקובץ הנוכחי", noFile: "לא הועלה קובץ", uptimeChecks: "{n} בדיקות ב-{d} הימים האחרונים",
  soc2Progress: "בתהליך: {n} מתוך {total} בקרות הושלמו", adaDraft: "נוסח הדוח הזה הוא טיוטה וטרם נבדק על ידי עורך דין.",
  deliveryLog: "יומן שליחה", channel: "ערוץ", recipient: "נמען", sent: "נשלח", failed: "נכשל", skipped: "דולג",
  payNote: "אפשר לשלם בחשבונית, בהזמנת רכש או בכרטיס. פרטי הכרטיס עוברים ישירות לספק התשלומים ולא מגיעים לשרתים שלנו.",
  vatCert: "אישור פטור ממע״מ", vatCertNote: "יש להעלות קובץ PDF, PNG או JPG (עד 5 MB). הצוות יאשר את הפטור לאחר בדיקה.",
  slaNote: "זמינות היא שיעור הבדיקות שהצליחו ב-30 הימים האחרונים. התקדמות SOC 2 נמדדת פנימית ואינה דוח ביקורת.",
  adaNote: "זהו תיעוד של אירועי סיוע שנרשמו בפלטפורמה.", deliveryNote: "התראות מוצגות כאן ונשלחות גם בדוא״ל, ב-SMS ובוואטסאפ כשהשירותים האלה מוגדרים.",
  navOverview: "סקירה", navSites: "אתרים", sitesIntro: "אתרי TA'AL שלכם, בזמן אמת מ-TA'AL.", workersActive: "{a} מתוך {t} עובדים פעילים", totalSites: "אתרים", totalWorkers: "עובדים", activeWorkers14d: "עובדים פעילים (14 יום)", mostActiveSites: "האתרים הפעילים ביותר השבוע", tasksCount: "{n} משימות", noRecentActivity: "אין פעילות בשבוע האחרון.", activeDefinition: "פעיל = התחבר או השלים משימה ב-14 הימים האחרונים. משימות = הושלמו ב-7 הימים האחרונים.",
  taalUsername: "שם משתמש ב-TA'AL", taalSignInHint: "התחברו עם חשבון העורך שלכם ב-TA'AL.", inviteNoteTaal: "המשתמש מתחבר עם חשבון העורך שלו ב-TA'AL. יש להזין את האימייל של החשבון הזה.", notSignedInYet: "טרם התחבר", userAdded: "המשתמש נוסף",
  appName: "TA'AL Work", signIn: "התחברות", signOut: "התנתקות", email: "אימייל", password: "סיסמה", forgot: "שכחת סיסמה?",
  sendLink: "שלח קישור לאיפוס", linkSent: "אם האימייל קיים, שלחנו קישור.", backToSignIn: "חזרה להתחברות",
  setPassword: "הגדרת סיסמה", newPassword: "סיסמה חדשה", passwordHint: "לפחות 10 תווים.", save: "שמירה",
  search: "חיפוש רישיונות, מחלקות או משתמשים...", alerts: "התראות", organization: "ארגון", language: "שפה", menu: "תפריט",
  close: "סגירה", loading: "טוען...", retry: "נסו שוב", cancel: "ביטול", confirm: "אישור", actions: "פעולות", status: "סטטוס",
  name: "שם", role: "תפקיד", department: "מחלקה", allDepartments: "כל המחלקות", refresh: "רענון", add: "הוספה", remove: "הסרה",
  download: "הורדה", back: "חזרה", next: "הבא", total: "סה״כ",
  navAccounts: "חשבונות TA'AL", navPortfolio: "תיק רישיונות", navPurchase: "אשף רכישה", navSeats: "הקצאת מושבים",
  navUtilization: "ניצול בזמן אמת", navBilling: "חיוב והזמנות רכש", navRenewal: "מרכז חידושים", navAudit: "יומן ביקורת ADA",
  navAlerts: "הגדרות התראות", navUsers: "משתמשים",
  kpiTotal: "סה״כ מושבים", kpiActive: "מוקצים", kpiBuffer: "מאגר פנוי", kpiExpiry: "ימים עד פקיעה",
  kpiAnnual: "השקעה שנתית חוזרת", quickActions: "פעולות מהירות", purchaseSeats: "רכישת מושבים", renewTier: "חידוש חבילה",
  exportAda: "ייצוא יומן ADA", contract: "מזהה חוזה", hub: "מרכז / מחלקה", tier: "חבילה", seats: "מושבים", used: "בשימוש",
  expiration: "תוקף", statusActive: "פעיל", statusExpiring: "פג בקרוב", statusExpired: "פג תוקף (לקריאה בלבד)",
  statusPending_po: "ממתין לאישור הזמנת רכש", statusSuspended: "מושעה",
  step1: "בחירת חבילה", step2: "כמות מושבים", step3: "תוספים", step4: "תשלום", seatCount: "מספר מושבים", term: "תקופה",
  years: "שנים", year: "שנה", priceNotSet: "המחיר טרם נקבע", totalDue: "סה״כ לתשלום", payBy: "תשלום", byInvoice: "חשבונית",
  byPo: "הזמנת רכש", poNumber: "מספר הזמנת רכש", budgetCode: "קוד תקציב", placeOrder: "ביצוע הזמנה", orderPlaced: "ההזמנה בוצעה",
  deptTree: "מחלקות", importRoster: "ייבוא רשימת עובדים", chooseCsv: "בחירת קובץ CSV", importNow: "ייבוא", worker: "עובד",
  jobRole: "תפקיד בעבודה", device: "מכשיר", lastActive: "פעילות אחרונה", noSeat: "ללא מושב", assign: "הקצאת מושב", revoke: "ביטול הקצאה",
  reassign: "הקצאה מחדש", transfer: "העברה", addWorker: "הוספת עובד", manage: "ניהול",
  utilization: "ניצול מושבים", idleSeats: "זיהוי מושבים לא פעילים", reclaim: "החזרה למאגר", daysIdle: "ימים ללא פעילות",
  timeline: "פעילות משמרת (24 שעות אחרונות)", logins: "כניסות", steps: "צעדים שהושלמו",
  paymentMethods: "אמצעי תשלום", billingContact: "איש קשר לחיוב ומס", taxId: "מספר עוסק", autoRenew: "חידוש שנתי אוטומטי",
  invoices: "היסטוריית חשבוניות", purchaseOrders: "הזמנות רכש",
  renewal: "חידוש רישיון", daysRemaining: "נותרו {n} ימים", seatExpansion: "הרחבת מושבים", signature: "הקלידו שם מלא לחתימה",
  renewNow: "חידוש", renewed: "חודש עד {d}",
  adaTitle: "יומן אירועי סיוע", event: "אירוע", when: "מתי", sampleData: "נתוני דוגמה", slaTitle: "רמת שירות", notMonitored: "טרם נמדד",
  evStep_guidance: "הדרכה צעד אחר צעד", evAi_pacing: "התאמת קצב בבינה מלאכותית", evWhatsapp_sos: "קריאת SOS בוואטסאפ",
  rules: "כללי הפעלה", ruleCapacity: "הגעה לתפוסת מושבים (%)", ruleIdle: "מושב לא פעיל (ימים ללא פעילות)",
  ruleExpiry: "החוזה פג בעוד (ימים)", enabled: "פעיל", email_: "אימייל", inApp: "באפליקציה", sms: "SMS", whatsapp: "וואטסאפ",
  sos: "הסלמת חירום SOS", notifications: "התראות אחרונות", adminLog: "פעילות מנהלים", saved: "נשמר.",
  accounts: "חשבונות TA'AL", accountsIntro: "צפייה בנתונים מחשבונות TA'AL שלכם.", seatsActive: "{a} מתוך {t} מושבים פעילים",
  sampleBanner: "נתוני דוגמה. אלה עדיין לא נתונים חיים של TA'AL.", plan: "חבילה", region: "אזור", recentActivity: "פעילות אחרונה",
  users: "משתמשים", addUser: "הוספת משתמש", roleOrg_admin: "מנהל ארגון", roleJob_coach: "מאמן עבודה", rolePlatform_admin: "מנהל TA'AL",
};

const ar: Record<string, string> = {
  byCard: "بطاقة أو حساب بنكي محفوظ", payNow: "ادفع الآن", paid: "مدفوعة", cardDetails: "بيانات البطاقة", addCard: "إضافة بطاقة",
  cardUnavailable: "تعذر تحميل نموذج البطاقة. تحقق من الاتصال وحاول مرة أخرى.",
  noChargeable: "أضف بطاقة أولاً للدفع بالبطاقة.", autoRenewNote: "عند التفعيل تُجدَّد التراخيص تلقائياً قبل انتهائها بأيام. تُخصم البطاقة المحفوظة إن وُجدت، وإلا تُصدر فاتورة.",
  uploadFile: "رفع ملف", currentFile: "الملف الحالي", noFile: "لم يتم رفع ملف", uptimeChecks: "{n} فحصاً في آخر {d} يوماً",
  soc2Progress: "قيد التنفيذ: اكتمل {n} من {total} ضوابط", adaDraft: "صياغة هذا التقرير مسودة ولم يراجعها محامٍ بعد.",
  deliveryLog: "سجل الإرسال", channel: "القناة", recipient: "المستلم", sent: "أُرسل", failed: "فشل", skipped: "تم تخطيه",
  payNote: "يمكنك الدفع بفاتورة أو بأمر شراء أو ببطاقة. تذهب بيانات البطاقة مباشرة إلى مزود الدفع ولا تصل إلى خوادمنا.",
  vatCert: "شهادة الإعفاء من ضريبة القيمة المضافة", vatCertNote: "ارفع ملف PDF أو PNG أو JPG (حتى 5 ميغابايت). يؤكد الفريق الإعفاء بعد مراجعته.",
  slaNote: "التوافر هو نسبة الفحوصات الناجحة خلال آخر 30 يوماً. يُتابَع تقدّم SOC 2 داخلياً وهو ليس تقرير تدقيق.",
  adaNote: "هذا سجل لأحداث المساعدة التي سجّلتها المنصة.", deliveryNote: "تظهر التنبيهات هنا وتُرسل أيضاً بالبريد الإلكتروني والرسائل القصيرة وواتساب عند إعداد هذه الخدمات.",
  navOverview: "نظرة عامة", navSites: "المواقع", sitesIntro: "مواقع TA'AL الخاصة بك، مباشرة من TA'AL.", workersActive: "{a} من {t} عاملًا نشطًا", totalSites: "المواقع", totalWorkers: "العمال", activeWorkers14d: "العمال النشطون (14 يومًا)", mostActiveSites: "أكثر المواقع نشاطًا هذا الأسبوع", tasksCount: "{n} مهام", noRecentActivity: "لا يوجد نشاط في الأسبوع الأخير.", activeDefinition: "نشط = سجّل الدخول أو أكمل مهمة خلال آخر 14 يومًا. المهام = المكتملة خلال آخر 7 أيام.",
  taalUsername: "اسم المستخدم في TA'AL", taalSignInHint: "سجّل الدخول بحساب المحرر في TA'AL.", inviteNoteTaal: "يسجّل الدخول بحساب المحرر في TA'AL. استخدم البريد الإلكتروني لذلك الحساب.", notSignedInYet: "لم يسجّل الدخول بعد", userAdded: "تمت إضافة المستخدم",
  appName: "TA'AL Work", signIn: "تسجيل الدخول", signOut: "تسجيل الخروج", email: "البريد الإلكتروني", password: "كلمة المرور",
  forgot: "هل نسيت كلمة المرور؟", sendLink: "إرسال رابط إعادة التعيين", linkSent: "إذا كان البريد موجودًا، فقد أرسلنا رابطًا.",
  backToSignIn: "العودة لتسجيل الدخول", setPassword: "تعيين كلمة المرور", newPassword: "كلمة مرور جديدة", passwordHint: "10 أحرف على الأقل.",
  save: "حفظ", search: "ابحث عن التراخيص أو الأقسام أو المستخدمين...", alerts: "التنبيهات", organization: "المؤسسة", language: "اللغة",
  menu: "القائمة", close: "إغلاق", loading: "جارٍ التحميل...", retry: "حاول مرة أخرى", cancel: "إلغاء", confirm: "تأكيد",
  actions: "الإجراءات", status: "الحالة", name: "الاسم", role: "الدور", department: "القسم", allDepartments: "كل الأقسام",
  refresh: "تحديث", add: "إضافة", remove: "إزالة", download: "تنزيل", back: "رجوع", next: "التالي", total: "الإجمالي",
  navAccounts: "حسابات TA'AL", navPortfolio: "محفظة التراخيص", navPurchase: "معالج الشراء", navSeats: "تخصيص المقاعد",
  navUtilization: "الاستخدام المباشر", navBilling: "الفوترة وأوامر الشراء", navRenewal: "مركز التجديد", navAudit: "سجل تدقيق ADA",
  navAlerts: "إعدادات التنبيهات", navUsers: "المستخدمون",
  kpiTotal: "إجمالي المقاعد", kpiActive: "مخصصة", kpiBuffer: "احتياطي", kpiExpiry: "أيام حتى الانتهاء",
  kpiAnnual: "الاستثمار السنوي المتكرر", quickActions: "إجراءات سريعة", purchaseSeats: "شراء مقاعد", renewTier: "تجديد الباقة",
  exportAda: "تصدير سجل ADA", contract: "رقم العقد", hub: "المركز / القسم", tier: "الباقة", seats: "المقاعد", used: "قيد الاستخدام",
  expiration: "الانتهاء", statusActive: "نشط", statusExpiring: "ينتهي قريبًا", statusExpired: "منتهي (للقراءة فقط)",
  statusPending_po: "بانتظار اعتماد أمر الشراء", statusSuspended: "موقوف",
  step1: "اختيار الباقة", step2: "عدد المقاعد", step3: "الإضافات", step4: "الدفع", seatCount: "عدد المقاعد", term: "المدة",
  years: "سنوات", year: "سنة", priceNotSet: "السعر غير محدد بعد", totalDue: "المبلغ المستحق", payBy: "الدفع", byInvoice: "فاتورة",
  byPo: "أمر شراء", poNumber: "رقم أمر الشراء", budgetCode: "رمز الميزانية", placeOrder: "تنفيذ الطلب", orderPlaced: "تم الطلب",
  deptTree: "الأقسام", importRoster: "استيراد قائمة العاملين", chooseCsv: "اختر ملف CSV", importNow: "استيراد", worker: "العامل",
  jobRole: "المهمة", device: "الجهاز", lastActive: "آخر نشاط", noSeat: "بدون مقعد", assign: "تخصيص مقعد", revoke: "إلغاء التخصيص",
  reassign: "إعادة التخصيص", transfer: "نقل", addWorker: "إضافة عامل", manage: "إدارة",
  utilization: "استخدام المقاعد", idleSeats: "كشف المقاعد الخاملة", reclaim: "استرجاع", daysIdle: "أيام الخمول",
  timeline: "نشاط الوردية (آخر 24 ساعة)", logins: "تسجيلات الدخول", steps: "الخطوات المكتملة",
  paymentMethods: "طرق الدفع", billingContact: "جهة اتصال الفوترة والضريبة", taxId: "الرقم الضريبي", autoRenew: "التجديد السنوي التلقائي",
  invoices: "سجل الفواتير", purchaseOrders: "أوامر الشراء",
  renewal: "تجديد الترخيص", daysRemaining: "متبقي {n} يومًا", seatExpansion: "زيادة المقاعد", signature: "اكتب اسمك الكامل للتوقيع",
  renewNow: "تجديد", renewed: "تم التجديد حتى {d}",
  adaTitle: "سجل أحداث المساعدة", event: "الحدث", when: "الوقت", sampleData: "بيانات تجريبية", slaTitle: "مستوى الخدمة", notMonitored: "غير مراقب بعد",
  evStep_guidance: "إرشاد خطوة بخطوة", evAi_pacing: "ضبط الوتيرة بالذكاء الاصطناعي", evWhatsapp_sos: "نداء استغاثة عبر واتساب",
  rules: "قواعد التنبيه", ruleCapacity: "بلوغ سعة المقاعد (%)", ruleIdle: "مقعد خامل (أيام بلا نشاط)",
  ruleExpiry: "ينتهي العقد خلال (أيام)", enabled: "مفعّل", email_: "البريد", inApp: "داخل التطبيق", sms: "رسالة SMS", whatsapp: "واتساب",
  sos: "تصعيد الطوارئ SOS", notifications: "أحدث التنبيهات", adminLog: "نشاط المسؤولين", saved: "تم الحفظ.",
  accounts: "حسابات TA'AL", accountsIntro: "اعرض بيانات حسابات TA'AL الخاصة بك.", seatsActive: "{a} من {t} مقعدًا نشطًا",
  sampleBanner: "بيانات تجريبية. هذه ليست بيانات TA'AL المباشرة بعد.", plan: "الباقة", region: "المنطقة", recentActivity: "النشاط الأخير",
  users: "المستخدمون", addUser: "إضافة مستخدم", roleOrg_admin: "مدير المؤسسة", roleJob_coach: "مدرب وظيفي", rolePlatform_admin: "مدير TA'AL",
};

const dictionaries: Record<Lang, Record<string, string>> = { en, he, ar };

export function translate(lang: Lang, key: string, vars?: Record<string, string | number>): string {
  let text = dictionaries[lang][key] ?? en[key] ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) text = text.replace(`{${k}}`, String(v));
  return text;
}

export const isRtl = (lang: Lang) => lang === "he" || lang === "ar";

/** Keys that exist in English but have no Hebrew or Arabic text yet (used by the translation tracker). */
export function untranslated(lang: "he" | "ar"): string[] {
  return Object.keys(en).filter((k) => !(k in dictionaries[lang]));
}

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (key: string, vars?: Record<string, string | number>) => string };
const I18nContext = createContext<Ctx>({ lang: "en", setLang: () => {}, t: (k) => k });

function initialLang(): Lang {
  try {
    const saved = localStorage.getItem("lang");
    if (saved === "en" || saved === "he" || saved === "ar") return saved;
  } catch { /* storage may be blocked */ }
  return "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = isRtl(lang) ? "rtl" : "ltr";
  }, [lang]);
  const value = useMemo<Ctx>(
    () => ({
      lang,
      setLang: (l) => {
        setLangState(l);
        try { localStorage.setItem("lang", l); } catch { /* ignore */ }
      },
      t: (key, vars) => translate(lang, key, vars),
    }),
    [lang],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export const useI18n = () => useContext(I18nContext);
