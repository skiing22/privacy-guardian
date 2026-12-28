/** Samples for demo visitors (S3). Every person, number and address is invented. */
export const DEMO_SAMPLES = [
  {
    name: 'Hospital note',
    text:
      'Patient Arjun Mehta, age 46, admitted on Tuesday, 24 November 2026 with fever and dehydration.\n' +
      'Emergency contact Vikram Das, phone +91 91234 56789, address Flat 8, Green Park Apartments, Bhopal.\n' +
      'Patient ID card submitted by Mohan Nair, Aadhaar 482917364505.',
  },
  {
    name: 'Bank message',
    text:
      'KYC update for Ramesh Iyer, PAN ABCPK1234D, IFSC HDFC0001234.\n' +
      'Payment of INR 1,250 sent to Aditi Verma at aditi.fake@sample.test on 26 November 2026.\n' +
      'Card ending 1111 was used. Full card: 4111 1111 1111 1111, holder Sanjay Gupta.',
  },
  {
    name: 'Delivery chat',
    text:
      'hey Ravi Kumar, call me back on +91 98765 43210 when you reach Kochi.\n' +
      'Delivery for Ritu Singh: House 17, Main Road, Ranchi, PIN 834001, phone +91 97654 32109.\n' +
      'Order ID 90384751 confirmed. Amount INR 2,499. OTP 558120. Thanks for shopping!',
  },
] as const
