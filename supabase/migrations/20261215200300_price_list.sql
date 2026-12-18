-- Opening price list: estimates in ILS before VAT, including supply and installation (PRD 5.1).
insert into public.price_items (category, name, unit, unit_price) values
  ('plants', 'עצים', 'unit', 350), ('plants', 'פרחים', 'unit', 12),
  ('plants', 'שיחים', 'unit', 45), ('plants', 'מטפסים', 'unit', 60),
  ('pots', 'עציץ פלסטיק', 'unit', 25), ('pots', 'עציץ גדול', 'unit', 220),
  ('pots', 'עציץ בינוני', 'unit', 120), ('pots', 'עציץ קטן', 'unit', 60), ('pots', 'אדנית', 'unit', 80),
  ('rockery', 'סלע גדול', 'unit', 250), ('rockery', 'סלע קטן', 'unit', 40),
  ('paving', 'ריצוף אבנים', 'sqm', 280), ('paving', 'ריצוף בלטות', 'sqm', 220),
  ('irrigation', 'טפטפות', 'sqm', 25), ('irrigation', 'ממטרה', 'unit', 90),
  ('irrigation', 'צינור השקיה', 'meter', 12),
  ('lawn', 'דשא טבעי', 'sqm', 45), ('lawn', 'דשא מלאכותי', 'sqm', 120);
