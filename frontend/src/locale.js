import messages from './translations.json'

const extra = {
  'Dark mode':['डार्क मोड','गडद मोड'], 'Light mode':['लाइट मोड','प्रकाश मोड'],
  'Install app':['ऐप इंस्टॉल करें','अ‍ॅप इन्स्टॉल करा'],
  'Use your browser menu to install or add to Home Screen.':['ब्राउज़र मेनू में इंस्टॉल या होम स्क्रीन पर जोड़ें चुनें।','ब्राउझर मेनूमध्ये इन्स्टॉल किंवा होम स्क्रीनवर जोडा निवडा.'],
  'Explore venues':['मैदान खोजें','मैदाने शोधा'], 'Illustrative map · fictional venues':['सांकेतिक नक्शा · काल्पनिक मैदान','प्रातिनिधिक नकाशा · काल्पनिक मैदाने'],
  'Zoom in':['बड़ा करें','मोठे करा'], 'Zoom out':['छोटा करें','लहान करा'],
  'Calendar':['कैलेंडर','दिनदर्शिका'], 'Limited':['कम उपलब्धता','मर्यादित'],
  'Open':['उपलब्ध','उपलब्ध'], 'Closed':['बंद','बंद'], 'Blocked':['बंद','अडवलेले'],
  'Held':['आरक्षित','राखीव'], 'Completed':['पूरा','पूर्ण'], 'Expired':['समाप्त','संपले'],
  'Share card':['कार्ड भेजें','कार्ड शेअर करा'], 'Download PNG':['PNG डाउनलोड करें','PNG डाउनलोड करा'],
  'Scan to join':['जुड़ने के लिए स्कैन करें','सामील होण्यासाठी स्कॅन करा'],
  'Match invitation':['मैच का निमंत्रण','सामन्याचे आमंत्रण'],
  'Any':['कोई भी','कोणतेही'], 'Goalkeeper':['गोलकीपर','गोलरक्षक'], 'Defender':['डिफेंडर','बचावपटू'],
  'Midfielder':['मिडफील्डर','मध्यरक्षक'], 'Forward':['फॉरवर्ड','आघाडीपटू'],
  'in':['शामिल','सहभागी'], 'out':['बाहर','बाहेर'], 'waiting':['प्रतीक्षा','प्रतीक्षा'],
  'Check your username and password.':['यूज़रनेम और पासवर्ड जाँचें।','नाव आणि पासवर्ड तपासा.'],
  'That username is taken.':['यह नाम पहले से लिया गया है।','हे नाव आधीच घेतले आहे.'],
  'This slot is no longer open. Choose another time.':['यह समय उपलब्ध नहीं है। दूसरा समय चुनें।','ही वेळ उपलब्ध नाही. दुसरी वेळ निवडा.'],
  'Use the six-digit local demo verification code.':['छह अंकों का डेमो कोड भरें।','सहा अंकी डेमो कोड भरा.'],
}
export const lang = ['en','hi','mr'].find(code => code === localStorage.getItem('language')) || 'en'
document.documentElement.lang = lang
export const locale = lang + '-IN'
export function t(key) {
  if (lang === 'en') return key
  return (messages[key] || extra[key])?.[lang === 'hi' ? 0 : 1] ?? key
}
