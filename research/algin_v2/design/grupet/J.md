# Grupi J — Ekzekutimi dhe menaxhimi i tregtisë

Varësitë: E, F, I. Përgjegjësia: Motori i ekzekutimit.

Pika e nisjes në repo: broker/order_engine.py, execution/trade_coordinator.py, execution/offline_management_engine.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## J.1

Rivlerëso sinjalin, kuotën, sesionin, riskun dhe rezervimet menjëherë para dërgimit. Regjistro intent dhe identitet të qëndrueshëm.

**Pranimi.** Një setup i pranuar lidhet me më së shumti një urdhër hyrës aktiv.

## J.2

Lidh fill, refuzim, anulim ose rezultat të panjohur me transaksionin, njësitë dhe çmimin faktik. Verifiko SL/TP pas fill-it.

**Pranimi.** Pozicion i mbrojtur ose karantinë e dukshme me alarm.

## J.3

Për BE, reduktim të pjesshëm dhe mbyllje të plotë ruaj një intent për fazë. Konfirmo njësitë e mbetura dhe mbrojtjen para veprimit pasues.

**Pranimi.** Restart në mes të veprimit nuk dyfishon reduktimin.

## J.4

Liro rezervimin vetëm pas rakordimit terminal. Për ndërhyrje manuale ose transaksion të huaj ndal hyrjet deri në rakordim.

**Pranimi.** Trajektore deri te mbyllja dhe rezultat neto i regjistruar vetëm një herë.

## Dorëzimi

Trajektore deri te mbyllja dhe rezultat neto i regjistruar vetëm një herë. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
