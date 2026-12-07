/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: {
          50: '#fbf8f2',
          100: '#f6f1e8',
          200: '#ece3d5',
          300: '#dfd2bd',
        },
        ink: {
          900: '#191713',
          800: '#2a2620',
          700: '#433d34',
          600: '#5f574b',
          500: '#7b7264',
        },
        accent: {
          50: '#fbefe9',
          100: '#f5d9cb',
          500: '#c24b2a',
          600: '#a83d20',
          700: '#87311a',
        },
        sage: {
          100: '#e4e9df',
          500: '#5f7357',
          600: '#4b5c45',
        },
        gold: '#b08a3e',
      },
      fontFamily: {
        display: ['Fraunces', 'Georgia', 'Cambria', 'serif'],
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
      },
      boxShadow: {
        lift: '0 18px 40px -24px rgba(25, 23, 19, 0.45)',
      },
      keyframes: {
        rise: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        fade: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
      animation: {
        rise: 'rise 0.45s cubic-bezier(0.22, 1, 0.36, 1) both',
        fade: 'fade 0.3s ease-out both',
      },
    },
  },
  plugins: [],
}
