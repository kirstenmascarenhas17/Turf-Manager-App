// Nearest-example retrieval using TF-IDF cosine similarity. Questions stay on the device.
const examples = {
  next: ['next booking', 'match time', 'when do we play', 'where is my turf', 'venue', 'kickoff', 'when is my next match', 'upcoming bookings', 'where do we play', 'what time is kick off', 'show my games', 'अगला मैच कब है','पुढचा सामना कधी आहे'],
  unpaid: ['who is yet to pay', 'who hasnt paid', 'who still needs to pay', 'dues', 'pending', 'who has not paid', 'who hasn’t paid', 'who owes money', 'pending payments', 'unpaid players', 'किसका भुगतान बाकी है', 'कोणाचे पैसे बाकी आहेत'],
  paid: ['who has paid', 'who paid already', 'paid players', 'किसने पैसे दिए', 'कोणी पैसे भरले'],
  mine: ['how much do I need to pay','amount I owe','how much is my share', 'how much do I owe', 'my balance', 'my share', 'how much have I paid', 'my payments', 'मेरा हिस्सा','माझा वाटा'],
  total: ['how much have we collected','how much is left','total cost','total amount due','payment status', 'how much is left to collect','total payments received', 'pitch price', 'booking cost', 'amount collected', 'कुल किराया', 'एकूण भाडे'],
  spots: ['how many players are coming','is there space', 'slots left', 'how many spots are left', 'player count', 'open places', 'roster size', 'how many joined', 'कितनी जगह खाली है', 'किती जागा आहेत'],
  history: ['past matches', 'booking history', 'previous games', 'last match', 'पिछले मैच','मागील सामने'],
  cancel: ['refund policy', 'cancellation deadline', 'cancel booking', 'रद्द करें','रद्द करा'],
}
const stop = new Set('a an the is are has have how what for to do we i of much my'.split(' '))
const tokens = text => ( text.toLowerCase().replace(/hasn['’]?t/g,'has not').match(/[\p{L}\p{M}\p{N}]+/gu) || []).filter(w=>!stop.has(w))
const docs = Object.entries(examples).flatMap(([intent, phrases])=>phrases.map(s=>[intent,new Set(tokens(s))]))
const weights = new Map()
for (const [,words] of docs) for (const word of words) weights.set(word,(weights.get(word)||0)+1)
for (const [word,count] of weights) weights.set(word,Math.log((docs.length+1)/count)**2)
const norm = words => Math.sqrt([...words].reduce((sum,w)=>sum+(weights.get(w)||12),0))

export function classify(question) {
  const query = new Set(tokens(question))
  let best = .32, result = null
  for (const [intent, words] of docs) {
    let dot = 0
    for (const word of words) if (query.has(word)) dot += weights.get(word)
    const score = dot/(norm(query)*norm(words))
    if (score > best) { result = intent; best = score }
  }
  return result
}
