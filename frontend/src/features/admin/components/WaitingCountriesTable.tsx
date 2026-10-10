import { Table, TableCell, TableRow } from '@/components/ui/Table';
import type { AdminOverview } from '@/types';

const HEADERS = ['Country', 'HRs signed up', 'JDs naming it'] as const;

/**
 * Countries no opening can be in yet, and the interest in each (2026-10-11):
 * HRs who signed up from it and wait, and JDs other HRs uploaded for it. The
 * most asked for first, which is the order to offer them in.
 */
export function WaitingCountriesTable({
  countries,
}: {
  countries: AdminOverview['waitingCountries'];
}) {
  return (
    <Table headers={HEADERS}>
      {countries.map((country) => (
        <TableRow key={country.code}>
          <TableCell className="font-medium max-md:pb-1.5">{country.name}</TableCell>
          <TableCell label="HRs signed up" className="tabular-nums">
            {country.hrUsers}
          </TableCell>
          <TableCell label="JDs naming it" className="tabular-nums">
            {country.jds}
          </TableCell>
        </TableRow>
      ))}
    </Table>
  );
}
