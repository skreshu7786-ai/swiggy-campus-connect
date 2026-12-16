/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        swiggy: {
          50: '#fff5ed',
          100: '#ffe7d4',
          500: '#fc8019',
          600: '#ea6c07',
          700: '#c25107',
        },
        campus: {
          900: '#161b26',
          800: '#1f2636',
          50: '#f8fafc',
        },
      },
    },
  },
  plugins: [],
}
