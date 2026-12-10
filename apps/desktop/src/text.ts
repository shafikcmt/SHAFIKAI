/** Every string the desktop app shows, in English and Bangla. */
export type Lang = "en" | "bn";

const en = {
  signInTitle: "Sign in to Shafik AI",
  signInIntro: "Your browser opens. Approve this computer there, and the app finishes by itself.",
  signInButton: "Sign in with browser",
  codeIntro: "Check that the browser shows this code:",
  waiting: "Waiting for you to approve in the browser…",
  openAgain: "Open the page again",
  cancel: "Cancel",
  signOut: "Sign out",
  hide: "Hide",
  signedOut: "This computer was signed out. Sign in again.",
  placeholder: "Ask anything…",
  send: "Send",
  speak: "Speak",
  stop: "Stop",
  listening: "Listening",
  hotkey: "Ctrl+Shift+Space shows or hides this bar.",
  hello: "Hi, I'm {name}. Type or tap Speak.",
  approvalsTitle: "Waiting for your OK",
  approve: "Approve",
  reject: "Reject",
  thinking: "Thinking…",
  micBlocked: "The microphone is blocked. Allow it in Windows settings.",
  error: "Something went wrong. Try again.",
  denied: "The sign-in was denied.",
  expired: "The code expired. Start again.",
  limit: "Your plan's device limit is reached. Sign out another device on the website first.",
} as const;

const bn: Record<keyof typeof en, string> = {
  signInTitle: "Shafik AI তে সাইন ইন করুন",
  signInIntro: "ব্রাউজার খুলবে। সেখানে এই কম্পিউটারকে অনুমতি দিন, বাকিটা অ্যাপ নিজেই করবে।",
  signInButton: "ব্রাউজার দিয়ে সাইন ইন",
  codeIntro: "ব্রাউজারে এই কোডটা দেখাচ্ছে কিনা মিলিয়ে নিন:",
  waiting: "ব্রাউজারে আপনার অনুমতির অপেক্ষায়…",
  openAgain: "পেজটা আবার খুলুন",
  cancel: "বাতিল",
  signOut: "সাইন আউট",
  hide: "লুকান",
  signedOut: "এই কম্পিউটার সাইন আউট হয়ে গেছে। আবার সাইন ইন করুন।",
  placeholder: "যা খুশি জিজ্ঞেস করুন…",
  send: "পাঠান",
  speak: "বলুন",
  stop: "থামুন",
  listening: "শুনছি",
  hotkey: "Ctrl+Shift+Space চাপলে এই বার দেখা যাবে বা লুকাবে।",
  hello: "হ্যালো, আমি {name}। লিখুন অথবা \"বলুন\" চাপুন।",
  approvalsTitle: "আপনার অনুমতির অপেক্ষায়",
  approve: "অনুমতি দিন",
  reject: "না",
  thinking: "ভাবছি…",
  micBlocked: "মাইক্রোফোন বন্ধ আছে। Windows settings থেকে চালু করুন।",
  error: "কিছু একটা ভুল হয়েছে। আবার চেষ্টা করুন।",
  denied: "সাইন ইন বাতিল করা হয়েছে।",
  expired: "কোডের মেয়াদ শেষ। আবার শুরু করুন।",
  limit: "আপনার প্ল্যানের ডিভাইস সীমা পূর্ণ। আগে ওয়েবসাইট থেকে অন্য একটা ডিভাইস সাইন আউট করুন।",
};

export type TextKey = keyof typeof en;

export function pickLang(navigatorLang: string | undefined): Lang {
  return (navigatorLang ?? "").toLowerCase().startsWith("bn") ? "bn" : "en";
}

export function tr(lang: Lang, key: TextKey, vars: Record<string, string> = {}): string {
  let text: string = lang === "bn" ? bn[key] : en[key];
  for (const [name, value] of Object.entries(vars)) text = text.replace(`{${name}}`, value);
  return text;
}

/** Turn a sign-in error code from the app core into a message key. */
export function signInError(code: string): TextKey {
  if (code === "access_denied") return "denied";
  if (code === "expired_token") return "expired";
  if (code === "device_limit") return "limit";
  if (code === "signed_out") return "signedOut";
  return "error";
}
