// 라우트 정의 (docs/05_frontend.md 3절)
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './auth/AuthContext';
import { GuestOnly, RequireAuth, RequireMenu } from './components/Guards';
import { Layout } from './components/Layout';
import { HomeRedirect } from './pages/HomeRedirect';
import { LoginPage } from './pages/LoginPage';
import { MePage } from './pages/MePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PasswordPage } from './pages/PasswordPage';
import { SignupPage } from './pages/SignupPage';
import { MemberDetailPage } from './pages/admin/MemberDetailPage';
import { MemberListPage } from './pages/admin/MemberListPage';
import { MemberNewPage } from './pages/admin/MemberNewPage';
import { PermissionsPage } from './pages/admin/PermissionsPage';
import { RawDataPage } from './pages/admin/RawDataPage';
import { RequestDetailPage } from './pages/admin/RequestDetailPage';
import { RequestListPage } from './pages/admin/RequestListPage';
import { ResultsPage } from './pages/admin/ResultsPage';
import { DashboardPage } from './pages/analytics/DashboardPage';
import { StationDetailPage } from './pages/analytics/StationDetailPage';
import { StationListPage } from './pages/analytics/StationListPage';
import { MyRequestsPage } from './pages/requests/MyRequestsPage';

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route element={<Layout />}>
              <Route index element={<HomeRedirect />} />
              <Route path="/me" element={<MePage />} />
              <Route path="/me/password" element={<PasswordPage />} />

              {/* 사용자 분석·요청 (docs/06 9.2절) */}
              <Route path="/dashboard" element={<RequireMenu code="DASHBOARD"><DashboardPage /></RequireMenu>} />
              <Route path="/stations" element={<RequireMenu code="STATIONS"><StationListPage /></RequireMenu>} />
              <Route
                path="/stations/:stationId"
                element={<RequireMenu code="STATIONS"><StationDetailPage /></RequireMenu>}
              />
              <Route path="/my/requests" element={<RequireMenu code="MY_REQUESTS"><MyRequestsPage /></RequireMenu>} />

              {/* 관리자 */}
              <Route path="/admin/members" element={<RequireMenu code="ADMIN_MEMBERS"><MemberListPage /></RequireMenu>} />
              <Route
                path="/admin/members/new"
                element={<RequireMenu code="ADMIN_MEMBERS" fn="create"><MemberNewPage /></RequireMenu>}
              />
              <Route path="/admin/members/:id" element={<RequireMenu code="ADMIN_MEMBERS"><MemberDetailPage /></RequireMenu>} />
              <Route path="/admin/permissions" element={<RequireMenu code="ADMIN_PERMISSIONS"><PermissionsPage /></RequireMenu>} />
              <Route path="/admin/raw" element={<RequireMenu code="ADMIN_RAW"><RawDataPage /></RequireMenu>} />
              <Route path="/admin/results" element={<RequireMenu code="ADMIN_RESULTS"><ResultsPage /></RequireMenu>} />
              <Route path="/admin/requests" element={<RequireMenu code="ADMIN_REQUESTS"><RequestListPage /></RequireMenu>} />
              <Route
                path="/admin/requests/:id"
                element={<RequireMenu code="ADMIN_REQUESTS"><RequestDetailPage /></RequireMenu>}
              />

              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
