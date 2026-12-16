export async function openTestCheckout(order, onClose) {
  if (!window.Razorpay) {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = 'https://checkout.razorpay.com/v1/checkout.js'
      script.onload = resolve
      script.onerror = () => reject(new Error('Could not load Razorpay Checkout.'))
      document.head.appendChild(script)
    })
  }
  const checkout = new window.Razorpay({
    ...order,
    name: 'Turf Manager',
    description: 'Test booking',
    handler: () => onClose(true),
    modal: { ondismiss: () => onClose(false) },
  })
  checkout.open()
}
