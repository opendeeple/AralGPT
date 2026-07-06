import { Routes, Route, Navigate } from 'react-router-dom'
import ChatAI from './pages/ChatAI'
import EmergencyAI from './pages/EmergencyAI'
import './index.css'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/chat" replace />} />
      <Route path="/chat" element={<ChatAI />} />
      <Route path="/emergency" element={<EmergencyAI />} />
    </Routes>
  )
}

export default App
