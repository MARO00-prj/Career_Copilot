import { FileQuestion } from 'lucide-react';
import { Link } from '../lib/router.jsx';
import { Button, EmptyState } from '../components/ui/index.js';

export function NotFoundPage() {
  return (
    <div className="py-10">
      <EmptyState
        icon={FileQuestion}
        title="Page not found"
        description="The page you requested does not exist or may have moved."
        action={
          <div className="flex flex-wrap justify-center gap-2">
            <Link to="/analyze">
              <Button variant="primary">Start new analysis</Button>
            </Link>
            <Link to="/history">
              <Button variant="secondary">View history</Button>
            </Link>
          </div>
        }
      />
    </div>
  );
}
