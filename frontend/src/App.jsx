import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Inicio from './paginas/Inicio';
import Alumno from './paginas/Alumno';
import Profesor from './paginas/Profesor';
import Reportes from './paginas/Reportes';
import Chat from './paginas/Chat';
import Login from './paginas/Login';
import RutaProtegida from './componentes/RutaProtegida';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Inicio />} />
        <Route path="/alumno" element={<Alumno />} />
        <Route path="/reportes" element={<Reportes />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/login" element={<Login />} />
        <Route
          path="/profesor"
          element={
            <RutaProtegida>
              <Profesor />
            </RutaProtegida>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
