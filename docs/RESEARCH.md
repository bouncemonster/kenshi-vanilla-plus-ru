# Почему выбран этот состав

Дата отбора: 8 декабря 2026. Точка отсчёта — уже установленный Reactive World RU
на Kenshi1.0.68; сохранения и исполняемый файл не понижались.

## Обзоры и коллекции

[Коллекция вокруг Reactive World](https://steamcommunity.com/sharedfiles/filedetails/?id=3208982428)
и [коллекция Vanilla+](https://steamcommunity.com/sharedfiles/filedetails/?id=3173428827)
использованы как источники кандидатов, а не как гарантия совместимости.
[Заметки автора UPK](https://www.nexusmods.com/kenshi/articles/161) учитывались
при выборе менее конфликтного слоя ресурсов.

## Авторские основания

- [Reactive World](https://steamcommunity.com/sharedfiles/filedetails/?id=1358096888)
  — основной overhaul; сохраняется последним. Genesis/Living World не накладываются поверх него.
- [Compressed Textures](https://steamcommunity.com/sharedfiles/filedetails/?id=1649794243)
  уменьшает разрешение части текстур; нет обещания измеренного FPS.
- [Water Optimizer](https://steamcommunity.com/sharedfiles/filedetails/?id=2974077189)
  и [KPM](https://steamcommunity.com/sharedfiles/filedetails/?id=2800302311)
  имеют авторские сведения о совместимости с выбранными текстурами. KPM не смешивается с PSO.
- [Русская карта](https://steamcommunity.com/sharedfiles/filedetails/?id=3726530358)
  сохранена отдельным пакетом; конфликтующий пакет loading screens1821969878 не добавлен.
- [More Combat Animation](https://steamcommunity.com/sharedfiles/filedetails/?id=1691422256)
  не объединяется с чужими MOD. Сторонние расы требуют своих патчей.
- [Let’s Talk](https://steamcommunity.com/sharedfiles/filedetails/?id=1575316590)
  повторяет имеющиеся реплики примерно через неделю; не заявлен новым корпусом диалогов.

## Проверка фактических конфликтов

Разобраны контейнеры FCS и 1228 файлов шести новых пакетов. Три одинаковых
идентификатора рас MCA/RW не имеют общих изменяемых полей или категорий ссылок.
Reactive World последним сохраняет русские имена. Water Optimizer и Let’s Talk
не пересекают записи RW; между новыми ресурсными деревьями нет одинаковых путей.
Это узкая проверка конкретной версии, не обещание совместимости любых других модов.

## Отложенные варианты

Less Foliage — нет подтверждённой совместимости с overhaul. Старый Slopeless
из Workshop не взят вместо более нового авторского исправления. RE_Kenshi/KEP,
которые требуют другой версии исполняемого файла, не служат основанием для
понижения Kenshi1.0.68. Масштабирование крупными overhaul требует отдельного профиля.
