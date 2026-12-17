import React, { useEffect, useState } from 'react'
import { ActivityIndicator, Linking, SafeAreaView, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native'

const origin = process.env.EXPO_PUBLIC_TURF_ORIGIN?.replace(/\/$/, '')
const valid = /^https:\/\/[^/]+$/.test(origin || '')
const date = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', weekday: 'short', month: 'short', day: 'numeric',
})
const time = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit',
})
const dateKey = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
})

function Button({ children, onPress }) {
  return <TouchableOpacity accessibilityRole="button" onPress={onPress} style={styles.button}>
    <Text style={styles.buttonText}>{children}</Text>
  </TouchableOpacity>
}

export default function App() {
  const [harbour, setHarbour] = useState(false)
  const [slots, setSlots] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const path = harbour ? '/harbour' : '/'
  useEffect(() => {
    if (!valid) return
    const abort = new AbortController()
    fetch(origin+'/api/slots?venue='+(harbour ? 'harbour' : 'five-yard'), { signal: abort.signal })
      .then(response => {
        if (!response.ok) throw new Error('Could not load availability.')
        return response.json()
      })
      .then(rows => setSlots(rows.filter(slot => slot.status === 'open').slice(0, 16)))
      .catch(problem => { if (!abort.signal.aborted) setError(problem.message) })
    return () => abort.abort()
  }, [harbour, attempt])

  async function open(path) {
    try { await Linking.openURL(origin+path) }
    catch { setError('Could not open the browser.') }
  }

  return <SafeAreaView style={styles.screen}>
    <ScrollView contentContainerStyle={styles.content}>
      <Text accessibilityRole="header" style={styles.title}>Turf Manager</Text>
      {!valid ? <Text>Set EXPO_PUBLIC_TURF_ORIGIN to your V2 HTTPS URL.</Text> : <>
        <Button onPress={() => { setSlots(null); setError(''); setHarbour(!harbour) }}>
          {harbour ? 'Switch to Five Yard' : 'Switch to Harbour'}
        </Button>
        <Text accessibilityRole="header" style={styles.heading}>{harbour ? 'Harbour Football Park' : 'Five Yard Football Club'}</Text>
        <View style={styles.actions}><Button onPress={() => open('/organizer')}>My games</Button>
          <Button onPress={() => open('/profile')}>Profile</Button></View>
        {error && <Text accessibilityRole="alert">{error}</Text>}
        <Button onPress={() => { setSlots(null); setError(''); setAttempt(attempt+1) }}>Refresh times</Button>
        {!slots && !error && <ActivityIndicator accessibilityLabel="Loading available times"/>}
        {slots?.length === 0 && <Text>No open times.</Text>}
        {slots?.map(slot => {
          const kickoff = new Date(slot.starts*1000)
          const query = '?date='+dateKey.format(kickoff)+'&slot='+slot.id+'#availability'
          return <View key={slot.id} style={styles.card}>
            <Text style={styles.heading}>{slot.pitch} · {slot.capacity} players</Text>
            <Text>{date.format(kickoff)} · {time.format(kickoff)} IST · ₹{slot.price/100}</Text>
            <Button onPress={() => open(path+query)}>Book in browser</Button>
          </View>
        })}
      </>}
    </ScrollView>
  </SafeAreaView>
}
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#eff6ef' },
  content: { padding: 24, gap: 12 },
  title: { fontSize: 34, fontWeight: '800', color: '#0c392b' },
  heading: { fontSize: 19, fontWeight: '700', color: '#0c392b' },
  actions: { flexDirection: 'row', gap: 10, flexWrap: 'wrap' },
  button: { alignSelf: 'flex-start', padding: 13, borderRadius: 12, backgroundColor: '#c4fa60' },
  buttonText: { color: '#102e22', fontWeight: '700' },
  card: { padding: 18, borderRadius: 18, gap: 8, backgroundColor: 'white' },
})
