# Plan rozszerzenia HR Managera

Zakres zatwierdzony: profil i zmiana hasła; administracyjna edycja kont i pracowników, audyt i ochrona ostatniego administratora; rozdzielenie decyzji managera od administratora; anulowanie oczekujących wniosków i procedura cofania zatwierdzonych przed rozpoczęciem; historia decyzji i uzasadnienia; osobna rola HR, ewidencja miesięczna, salda, filtry i eksport CSV; wymuszanie zmiany hasła, sesje oraz powiadomienia wewnętrzne z licznikami.

Poza zakresem: naliczanie wynagrodzeń, powiadomienia e-mail, automatyczne korekty historycznych nieobecności.

Etapy A–G wdrażane osobnymi PR. Każdy etap wymaga aktualizacji testów, zielonego CI oraz przeglądu uprawnień przed scaleniem. Nie rozszerzać istniejącego klienta hr-api do pełnej administracji Keycloak. Przy anulowaniu zachować historię; saldo zwalniać dopiero po skutecznym anulowaniu, w transakcji z blokadą pracownika i wniosku. Raporty HR ograniczyć do danych potrzebnych do ewidencji; bez ujawniania dokumentacji medycznej. Nie wdrażać automatycznie na działające Remote Demo.

Stan tego PR: etap A, kontaktowy profil i inicjowanie zmiany hasła. Pozostałe etapy są planem, nie funkcjami już dostępnymi.
