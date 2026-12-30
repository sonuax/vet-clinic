// шрифти віддаємо самі, без запитів до Google Fonts
import '@fontsource-variable/nunito'
import '@fontsource/fira-sans-extra-condensed/900.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthProvider } from './context/AuthContext'
import './index.css'
import './styles/forms.css'

const render = () =>
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </StrictMode>,
  )

// Головна: перший кадр — одразу нашими шрифтами. Із запасними текст переноситься інакше, і після підвантаження
// шрифтів блоки зсуваються (CLS). Чекаємо не довше FONT_WAIT_MS, далі показуємо як є.
const FONT_WAIT_MS = 1500
const SAMPLE = 'VetConnect Турбота'
if (window.location.pathname === '/' && 'fonts' in document) {
  Promise.race([
    Promise.all([
      document.fonts.load('600 16px "Nunito Variable"', SAMPLE),
      document.fonts.load('900 16px "Fira Sans Extra Condensed"', SAMPLE),
    ]),
    new Promise((resolve) => setTimeout(resolve, FONT_WAIT_MS)),
  ]).finally(render)
} else {
  render()
}
