# Kadry i płace

Rola HR ma dostęp do dedykowanej ewidencji miesięcznej i eksportu CSV, edycji imienia i nazwiska oraz limitów urlopowych. Nie otrzymuje globalnego dostępu do endpointów wniosków, załączników ani historii decyzji. Zachowuje dostęp do własnych wniosków. Nie może zatwierdzać, zarządzać kontami, rolami ani Keycloak.

Raport przedstawia dni robocze według typu zatwierdzonej nieobecności lub pracy zdalnej. Prośby o cofnięcie pozostają skuteczne do akceptacji. Salda są roczne, nie miesięczne. Raport nie jest listą płac ani ewidencją faktycznego czasu pracy. CSV jest kodowany UTF-8 z BOM i separatorem średnikowym.

Administrator nadaje HR przez panel kont, wymagane powiązanie z pracownikiem. Brak nowej migracji: rola jest istniejącym polem tekstowym. Nie zmieniamy uprawnień Keycloak.

Formularz edycji zapisuje dane i limit atomowo przez PUT /hr/employees/{id}/year/{year}; niepoprawny limit odrzuca całą operację. Audyt zawiera nazwy zmienionych pól.
